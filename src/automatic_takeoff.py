from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from queue import Empty, Full, Queue
from threading import Event, Thread
import logging
import math
import time
from typing import Callable, Sequence

import cv2
import numpy as np

from .exporter import decode_packet
from .models import FramePacket
from .motion_segmentation import shoe_foreground_mask
from .shoe_evidence import find_planted_shoe
from .takeoff_assist import TakeoffCandidate, detect_takeoff_candidate
from .top_view_projection import ProjectionCalibration, estimate_foot_polygon, measure_projected_foot


_LOGGER = logging.getLogger("long_jump_replay.automatic_takeoff")


class MonitorState(str, Enum):
    DISARMED = "disarmed"
    ARMING = "arming"
    ARMED = "armed"
    APPROACH = "approach"
    COOLDOWN = "cooldown"


class AdvisoryStatus(str, Enum):
    VALID = "valid"
    FOUL = "foul"
    REVIEW = "review"


@dataclass(frozen=True, slots=True)
class TakeoffEvent:
    timestamp_ns: int
    confidence: float


@dataclass(frozen=True, slots=True)
class AutomaticAdvisory:
    status: AdvisoryStatus
    confidence: float
    frame_index: int
    signed_clearance_cm: float | None
    uncertainty_cm: float | None
    reason: str
    elapsed_ms: float
    engine: str = "temporal-classical-v1"
    reason_key: str = ""
    clear_evidence: bool = False


@dataclass(frozen=True, slots=True)
class _Sample:
    timestamp_ns: int
    roi_bgr: np.ndarray
    line: tuple[tuple[float, float], tuple[float, float]] | None


class AutomaticTakeoffMonitor:
    """Bounded, low-resolution live event gate.

    The monitor only identifies a likely take-off instant. It never classifies
    a jump and never touches the capture thread. The latest reduced ROI replaces
    an older queued sample when a slow CPU falls behind.
    """

    def __init__(self, callback: Callable[[TakeoffEvent], None], *, width: int = 192,
                 sample_hz: float = 26.0, cooldown_seconds: float = 1.5,
                 warning_callback: Callable[[str], None] | None = None) -> None:
        self.callback = callback
        self.warning_callback = warning_callback
        self.width = max(96, min(320, int(width)))
        self.sample_period = 1.0 / max(4.0, min(30.0, float(sample_hz)))
        self.cooldown_seconds = max(.5, float(cooldown_seconds))
        self._queue: Queue[_Sample] = Queue(maxsize=1)
        self._stop = Event()
        self._thread = Thread(target=self._loop, name="automatic-takeoff-gate", daemon=True)
        self._last_timestamp_ns: int | None = None
        self._enabled = False
        self.state = MonitorState.DISARMED
        self._previous: np.ndarray | None = None
        self._still_frames = 0
        self._active_frames = 0
        self._quiet_after_active = 0
        self._peak: tuple[float, int] = (0.0, 0)
        self._first_active_timestamp_ns = 0
        self._cooldown_until = 0.0
        self._last_drift_warning = 0.0
        self.last_motion = 0.0
        self.last_proximity = 0.0

    def start(self) -> None:
        if not self._thread.is_alive():
            self._thread.start()

    def stop(self, timeout: float = 1.0) -> list[str]:
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(max(0.0, timeout))
        return [self._thread.name] if self._thread.is_alive() else []

    def reset(self) -> None:
        self._enabled = False
        self._last_timestamp_ns = None
        self.state = MonitorState.DISARMED
        self._previous = None
        self._still_frames = self._active_frames = self._quiet_after_active = 0
        self._peak = (0.0, 0)
        self._first_active_timestamp_ns = 0
        self.last_motion = 0.0
        self.last_proximity = 0.0

    def offer(self, frame: np.ndarray, timestamp_ns: int, roi: Sequence[float],
              foul_line: Sequence[Sequence[float]] | None, *, enabled: bool) -> None:
        if not enabled or frame is None or frame.ndim != 3:
            if self._enabled:
                self.reset()
            return
        self._enabled = True
        elapsed = timestamp_ns - self._last_timestamp_ns if self._last_timestamp_ns is not None else -1
        if 0 <= elapsed < (self.sample_period - .002) * 1e9:
            return
        self._last_timestamp_ns = timestamp_ns
        h, w = frame.shape[:2]
        x, y, rw, rh = (float(value) for value in roi)
        x0, y0 = max(0, int(x * w)), max(0, int(y * h))
        x1, y1 = min(w, max(x0 + 2, int((x + rw) * w))), min(h, max(y0 + 2, int((y + rh) * h)))
        crop = frame[y0:y1, x0:x1]
        scale = min(1.0, self.width / max(1, crop.shape[1]))
        if scale < 1.0:
            crop = cv2.resize(crop, (max(16, int(crop.shape[1] * scale)), max(16, int(crop.shape[0] * scale))), interpolation=cv2.INTER_AREA)
        line = None
        if foul_line is not None and len(foul_line) == 2:
            points = []
            for px, py in foul_line:
                points.append(((float(px) * w - x0) * scale, (float(py) * h - y0) * scale))
            line = (points[0], points[1])
        sample = _Sample(int(timestamp_ns), crop.copy(), line)
        try:
            self._queue.put_nowait(sample)
        except Full:
            try:
                self._queue.get_nowait()
                self._queue.task_done()
            except Empty:
                pass
            try:
                self._queue.put_nowait(sample)
            except Full:
                pass

    @staticmethod
    def _metrics(previous: np.ndarray, current: np.ndarray,
                 line: tuple[tuple[float, float], tuple[float, float]] | None) -> tuple[float, float]:
        mask = shoe_foreground_mask(current, previous)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        total = float(mask.size)
        motion, proximity = 0.0, 0.0 if line else 1.0
        if line:
            a, b = np.asarray(line, np.float32)
            vector = b - a
            denominator = max(1e-6, float(np.linalg.norm(vector)))
            corridor = max(9.0, min(mask.shape) * .18)
        for contour in contours:
            area = float(cv2.contourArea(contour))
            short, long = sorted(cv2.minAreaRect(contour)[1])
            if not total * .0012 <= area <= total * .24 or short < 2 or long > short * 9:
                continue
            motion += area / total
            if line:
                relative = contour.reshape(-1, 2) - a
                distances = (vector[0] * relative[:, 1] - vector[1] * relative[:, 0]) / denominator
                distance = 0.0 if distances.min() <= 0 <= distances.max() else float(np.min(np.abs(distances)))
                proximity = max(proximity, math.exp(-distance / corridor))
        return motion, proximity

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                sample = self._queue.get(timeout=.1)
            except Empty:
                continue
            try:
                if not self._enabled:
                    continue
                if self._previous is None or self._previous.shape != sample.roi_bgr.shape:
                    self._previous = sample.roi_bgr
                    self.state = MonitorState.ARMING
                    continue
                motion, proximity = self._metrics(self._previous, sample.roi_bgr, sample.line)
                self.last_motion = motion
                self.last_proximity = proximity
                self._previous = sample.roi_bgr
                now = time.perf_counter()
                if now < self._cooldown_until:
                    self.state = MonitorState.COOLDOWN
                    continue
                active = (motion >= .006 and proximity >= .24) or (motion >= .0035 and proximity >= .62)
                quiet = motion <= .0045
                if self.state in {MonitorState.DISARMED, MonitorState.ARMING, MonitorState.COOLDOWN}:
                    self.state = MonitorState.ARMING
                    self._still_frames = self._still_frames + 1 if quiet else 0
                    if self._still_frames >= 3:
                        self.state = MonitorState.ARMED
                elif self.state is MonitorState.ARMED:
                    if active:
                        self.state = MonitorState.APPROACH
                        self._active_frames = 1
                        self._quiet_after_active = 0
                        self._peak = (motion * (.55 + .45 * proximity), sample.timestamp_ns)
                        self._first_active_timestamp_ns = sample.timestamp_ns
                elif self.state is MonitorState.APPROACH:
                    if active:
                        self._active_frames += 1
                        self._quiet_after_active = 0
                        score = motion * (.55 + .45 * proximity)
                        if score > self._peak[0]:
                            self._peak = (score, sample.timestamp_ns)
                    elif quiet:
                        self._quiet_after_active += 1
                    strong_single_sample = self._peak[0] >= .050
                    if (self._active_frames >= 2 or strong_single_sample) and (self._quiet_after_active >= 2 or self._active_frames >= 18):
                        confidence = max(.0, min(1.0, self._peak[0] / .055))
                        # The later motion peak is commonly the shoe leaving
                        # or a following shadow. Analyse the first near-line
                        # activity, while the shoe is still in the frame.
                        event_timestamp_ns = self._first_active_timestamp_ns or self._peak[1]
                        event = TakeoffEvent(event_timestamp_ns, confidence)
                        self._cooldown_until = now + self.cooldown_seconds
                        self.state = MonitorState.COOLDOWN
                        self._still_frames = self._active_frames = self._quiet_after_active = 0
                        self._peak = (0.0, 0)
                        self._first_active_timestamp_ns = 0
                        _LOGGER.info(
                            "automatic_takeoff_event timestamp_ns=%s confidence=%.3f motion=%.4f proximity=%.3f",
                            event.timestamp_ns, event.confidence, self.last_motion, self.last_proximity,
                        )
                        self.callback(event)
                    elif self._quiet_after_active >= 4 or sample.timestamp_ns - self._first_active_timestamp_ns > 1_000_000_000:
                        self.state = MonitorState.ARMING
                        self._still_frames = self._active_frames = self._quiet_after_active = 0
                        self._first_active_timestamp_ns = 0
            except Exception:
                _LOGGER.exception("automatic take-off live gate failed")
                self.reset()
            finally:
                self._queue.task_done()


def analyse_attempt(packets: Sequence[FramePacket], target_timestamp_ns: int,
                    roi: tuple[float, float, float, float], calibration: ProjectionCalibration,
                    *, before_seconds: float = .65, after_seconds: float = .30,
                    target_width: int = 256,
                    foul_area: Sequence[Sequence[float]] = (),
                    candidate: TakeoffCandidate | None = None) -> AutomaticAdvisory:
    """Create a conservative temporal advisory from a bounded attempt window."""
    started = time.perf_counter()
    fallback_index = (
        min(range(len(packets)), key=lambda index: abs(packets[index].timestamp_ns - target_timestamp_ns))
        if packets else 0
    )
    if not packets:
        return AutomaticAdvisory(AdvisoryStatus.REVIEW, 0.0, 0, None, None,
                                 "No buffered frames were available.", (time.perf_counter() - started) * 1000)

    analysis_width = max(640, min(720, int(target_width) * 3))
    reduced_cache: dict[int, np.ndarray] = {}

    def reduced(index: int) -> np.ndarray:
        if index not in reduced_cache:
            frame = decode_packet(packets[index])
            scale = min(1.0, analysis_width / max(1, frame.shape[1]))
            if scale < 1.0:
                frame = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            reduced_cache[index] = frame
        return reduced_cache[index]

    if len(foul_area) == 4:
        # Keep the manually selected evidence frame, but let the live gate
        # supply only a time window. A motion peak can be a departing shadow.
        required_index = candidate.frame_index if candidate else None
        anchor = required_index if required_index is not None else fallback_index
        anchor_ns = packets[anchor].timestamp_ns
        search_before = .09 if candidate else min(.40, max(.10, before_seconds))
        search_after = .09 if candidate else min(.30, max(.18, after_seconds))
        pair = find_planted_shoe(
            packets, reduced, anchor_ns,
            anchor_ns - int(search_before * 1e9), anchor_ns + int(search_after * 1e9),
            calibration, foul_area, required_index=required_index,
        )
        status, confidence = AdvisoryStatus.REVIEW, 0.0
        frame_index = anchor
        reason = "No reliable planted shoe was visible in consecutive frames."
        reason_key = "assist.automatic.evidence_no_shoe"
        if pair:
            first, second = pair
            frame_index = anchor if candidate else first.frame_index
            if first.crossing and second.crossing:
                status, confidence = AdvisoryStatus.FOUL, .90
                reason = "The planted shoe crosses to the foul side of the calibrated line."
                reason_key = "assist.automatic.evidence_foul"
            elif first.clear and second.clear:
                status, confidence = AdvisoryStatus.VALID, .88
                reason = "The planted shoe stays on the legal side of the calibrated line."
                reason_key = "assist.automatic.evidence_valid"
            else:
                reason = "The edge of the planted shoe could not be separated reliably from the foul line."
                reason_key = "assist.automatic.evidence_boundary"
        return AutomaticAdvisory(
            status, confidence, frame_index, None, None, reason,
            (time.perf_counter() - started) * 1000, engine="planted-shoe-line-side-v2",
            reason_key=reason_key,
            clear_evidence=status is not AdvisoryStatus.REVIEW,
        )

    if calibration.visible_board_only:
        return AutomaticAdvisory(
            AdvisoryStatus.REVIEW, 0.0, fallback_index, None, None,
            "The visible board needs a confirmed foul area for automatic advice.",
            (time.perf_counter() - started) * 1000,
            reason_key="assist.automatic.needs_foul_area",
        )

    detected_candidate = candidate or detect_takeoff_candidate(
        packets, target_timestamp_ns, roi, before_seconds, after_seconds, target_width,
    )
    if detected_candidate is None:
        return AutomaticAdvisory(
            AdvisoryStatus.REVIEW, 0.0, fallback_index, None, None,
            "No reliable take-off frame was found.", (time.perf_counter() - started) * 1000,
        )
    anchor_index = detected_candidate.frame_index

    def bounded(index: int) -> int:
        return max(0, min(len(packets) - 1, int(index)))

    measurement_selected = sorted(
        {bounded(anchor_index), *(bounded(i) for i in detected_candidate.usable_frame_indices)},
        key=lambda index: (abs(index - anchor_index), index),
    )[:3]
    verdict_index = bounded(anchor_index)

    reference_indices = [bounded(detected_candidate.frame_index + offset) for offset in (-8, -6, 6, 8)]
    references = [reduced(index) for index in sorted(set(reference_indices)) if index not in measurement_selected]
    measurements: list[tuple[int, object, bool]] = []
    for index in measurement_selected:
        frame = reduced(index)
        estimate = estimate_foot_polygon(
            frame, references, roi, calibration.board_corners, calibration.foul_line, calibration,
        )
        if estimate is None:
            continue
        measurement = measure_projected_foot(
            estimate.polygon_px, calibration, (frame.shape[1], frame.shape[0]), estimate.confidence,
        )
        xs = [point[0] for point in estimate.polygon_px]
        ys = [point[1] for point in estimate.polygon_px]
        x, y, rw, rh = roi
        margin = max(3.0, min(frame.shape[:2]) * .004)
        clipped = (
            min(xs) <= x * frame.shape[1] + margin
            or max(xs) >= (x + rw) * frame.shape[1] - margin
            or min(ys) <= y * frame.shape[0] + margin
            or max(ys) >= (y + rh) * frame.shape[0] - margin
        )
        measurements.append((index, measurement, clipped))
    elapsed = (time.perf_counter() - started) * 1000
    if not measurements:
        return AutomaticAdvisory(
            AdvisoryStatus.REVIEW, detected_candidate.confidence, detected_candidate.frame_index,
            None, None, "The shoe outline was not reliable enough.", elapsed,
        )
    over = [
        (index, item, clipped)
        for index, item, clipped in measurements
        if item.signed_clearance_cm < -item.uncertainty_cm
    ]
    clear = [
        (index, item, clipped)
        for index, item, clipped in measurements
        if item.signed_clearance_cm > item.uncertainty_cm and not clipped
    ]
    if len(over) >= 2:
        index, item, _clipped = min(over, key=lambda row: row[1].signed_clearance_cm)
        confidence = min(
            detected_candidate.confidence,
            sum(row[1].confidence for row in over) / len(over),
        )
        if confidence >= .72:
            return AutomaticAdvisory(
                AdvisoryStatus.FOUL, confidence, verdict_index, item.signed_clearance_cm,
                item.uncertainty_cm,
                "The sole edge crossed the calibrated foul plane in consecutive frames.", elapsed,
                clear_evidence=len(over) == len(measurements) and all(not row[2] for row in over),
            )
    if len(clear) >= 3 and len(clear) == len(measurements):
        index, item, _clipped = min(clear, key=lambda row: row[1].signed_clearance_cm)
        confidence = min(
            detected_candidate.confidence,
            sum(row[1].confidence for row in clear) / len(clear),
        )
        if confidence >= .82:
            return AutomaticAdvisory(
                AdvisoryStatus.VALID, confidence, verdict_index, item.signed_clearance_cm,
                item.uncertainty_cm,
                "The complete visible sole stayed behind the calibrated foul plane.", elapsed,
                clear_evidence=True,
            )
    nearest = min(measurements, key=lambda row: abs(row[1].signed_clearance_cm))
    return AutomaticAdvisory(
        AdvisoryStatus.REVIEW,
        min(detected_candidate.confidence, nearest[1].confidence),
        verdict_index, nearest[1].signed_clearance_cm, nearest[1].uncertainty_cm,
        "The image, edge distance, or temporal agreement is not strong enough for automatic advice.",
        elapsed,
    )
