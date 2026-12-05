from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Sequence

import cv2
import numpy as np

from .board_geometry import curved_foul_outline
from .models import FramePacket
from .motion_segmentation import shoe_foreground_mask
from .top_view_projection import ProjectionCalibration, camera_legal_normal


@dataclass(frozen=True, slots=True)
class ShoeEvidence:
    frame_index: int
    bounds: tuple[int, int, int, int]
    area: float
    crossing: bool
    clear: bool


def _box_agreement(first: ShoeEvidence, second: ShoeEvidence) -> float:
    x, y, w, h = first.bounds
    a, b, u, v = second.bounds
    intersection = max(0, min(x + w, a + u) - max(x, a)) * max(0, min(y + h, b + v) - max(y, b))
    return intersection / max(1, w * h + u * v - intersection)


def find_planted_shoe(
    packets: Sequence[FramePacket],
    frame_at: Callable[[int], np.ndarray],
    target_ns: int,
    start_ns: int,
    end_ns: int,
    calibration: ProjectionCalibration,
    foul_area: Sequence[Sequence[float]],
    *,
    required_index: int | None = None,
) -> tuple[ShoeEvidence, ShoeEvidence] | None:
    """Find a stable shoe and check its foreground against the calibrated line."""
    window = [i for i, packet in enumerate(packets) if start_ns <= packet.timestamp_ns <= end_ns]
    if len(window) < 2:
        return None

    # Keep reference selection in seconds so the model works with both slow
    # file sources and high-speed capture. At startup, use the frames available
    # before the trigger, with a median to suppress an isolated damaged block.
    before = [i for i, packet in enumerate(packets) if target_ns - 800_000_000 <= packet.timestamp_ns < start_ns]
    if len(before) < 3:
        before = [i for i, packet in enumerate(packets) if packet.timestamp_ns < target_ns - 75_000_000]
    if len(before) < 3:
        return None
    samples = np.linspace(0, len(before) - 1, min(5, len(before)), dtype=int)
    sample_indices = [before[i] for i in samples]

    height, width = frame_at(sample_indices[0]).shape[:2]
    scale = np.asarray((width, height), np.float32)
    board = cv2.convexHull(np.asarray(calibration.board_corners, np.float32) * scale)
    foul = cv2.convexHull(np.asarray(foul_area, np.float32) * scale)
    line = np.asarray(calibration.foul_line, np.float32) * scale
    along = line[1] - line[0]
    length = float(np.linalg.norm(along))
    if length < 10 or cv2.contourArea(foul) < 20 or cv2.contourArea(board) < 20:
        return None
    along /= length
    shoe_scale = min(length, max(width, height) * .32)
    margin = .55 * shoe_scale
    points = np.concatenate((board, foul), axis=0).reshape(-1, 2)
    left, top = np.maximum(0, np.floor(points.min(axis=0) - margin)).astype(int)
    right, bottom = np.minimum(scale, np.ceil(points.max(axis=0) + margin)).astype(int)
    if right - left < 8 or bottom - top < 8:
        return None
    offset = np.asarray((left, top), np.float32)
    local_board, local_foul = board - offset, foul - offset
    shape = (bottom - top, right - left)
    reference = np.median(
        [frame_at(i)[top:bottom, left:right] for i in sample_indices], axis=0,
    ).astype(np.uint8)
    legal_normal = camera_legal_normal(calibration, (width, height))
    local_line = line - offset
    outline = curved_foul_outline(reference, local_foul, local_line)
    y, x = np.ogrid[:shape[0], :shape[1]]
    x, y = x - local_line[0, 0], y - local_line[0, 1]
    clearance = x * legal_normal[0] + y * legal_normal[1]
    if len(outline) > 4:
        boundary_points = outline[:-2] - local_line[0]
        position = x * along[0] + y * along[1]
        clearance -= np.interp(position, boundary_points @ along, boundary_points @ legal_normal)
    tolerance = max(1, round(width / 480))
    interior = (clearance < -tolerance).astype(np.uint8)
    boundary = (clearance <= tolerance).astype(np.uint8)
    gap = max(2, round(shoe_scale * .065))
    join = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * gap + 1, 2 * gap + 1))

    # Uniformly bound decoding on long/high-FPS windows. Use neighbouring
    # samples to require persistence, including on an operator-selected frame.
    step = max(1, (len(window) + 35) // 36)
    indices = set(window[::step])
    if required_index in window:
        indices.update(i for i in window if abs(i - required_index) <= step)
    observed: list[tuple[int, list[ShoeEvidence]]] = []
    for index in sorted(indices):
        frame = frame_at(index)
        if frame.shape[:2] != (height, width):
            continue
        crop = frame[top:bottom, left:right]
        foreground = shoe_foreground_mask(crop, reference)
        merged = cv2.morphologyEx(foreground, cv2.MORPH_CLOSE, join)
        contours, _ = cv2.findContours(merged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        candidates: list[ShoeEvidence] = []
        for contour in contours:
            area = cv2.contourArea(contour)
            if not max(20, shoe_scale ** 2 * .009) <= area <= shoe_scale ** 2 * .65:
                continue
            short, long = sorted(cv2.minAreaRect(contour)[1])
            if short < 3 or long > short * 10 or long > shoe_scale * 1.18:
                continue
            outline = contour.reshape(-1, 2)
            if np.ptp(outline @ along) > length * .58:
                # The black strip and disturbances that follow it span much
                # more of the calibrated edge than one shoe.
                continue
            if max(cv2.pointPolygonTest(local_board, tuple(map(float, p)), True) for p in outline) < -shoe_scale * .27:
                continue
            x, y, w, h = cv2.boundingRect(contour)
            component = np.zeros((h, w), np.uint8)
            cv2.drawContours(component, [contour - (x, y)], -1, 1, cv2.FILLED)
            region = np.s_[y:y + h, x:x + w]
            visible = component & foreground[region]
            pixels = cv2.countNonZero(visible)
            if pixels < max(16, area * .30):
                continue
            crossing_pixels = cv2.countNonZero(visible & interior[region])
            # Confirm a crossing with changed pixels past the judging line. The
            # region joined to associate shoe parts supplies no crossing pixels.
            crossing = crossing_pixels >= max(5, pixels * .008)
            clipped = x <= 1 or x + w >= shape[1] - 1 or y + h >= shape[0] - 1
            clear = not clipped and not cv2.countNonZero(visible & boundary[region])
            candidates.append(ShoeEvidence(index, (x, y, w, h), float(pixels), crossing, clear))
        observed.append((index, candidates))

    pairs = [
        (first, second)
        for (i, previous), (j, current) in zip(observed, observed[1:])
        if packets[j].timestamp_ns - packets[i].timestamp_ns <= 90_000_000
        and (required_index is None or required_index in {i, j})
        for first in previous
        for second in current
        if _box_agreement(first, second) >= .53
    ]
    if not pairs:
        return None
    largest = max(min(first.area, second.area) for first, second in pairs)
    # The first stable, substantial appearance is the planted shoe. Later
    # motion peaks can be the departing foot, moving shadow or codec damage.
    return min(
        ((a, b) for a, b in pairs if min(a.area, b.area) >= .60 * largest),
        key=lambda pair: (pair[0].frame_index, -_box_agreement(*pair)),
    )
