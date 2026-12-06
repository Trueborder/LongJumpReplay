from __future__ import annotations

import time

import cv2
import numpy as np

from src import automatic_takeoff as module
from src.automatic_takeoff import AdvisoryStatus, AutomaticTakeoffMonitor, analyse_attempt
from src.models import FramePacket
from src.takeoff_assist import TakeoffCandidate
from src.top_view_projection import FootEstimate, ProjectionCalibration, ProjectionMeasurement


def _packets(count: int = 5) -> list[FramePacket]:
    return [FramePacket(index, index * 40_000_000, b"jpeg", 100, 100) for index in range(count)]


def _calibration() -> ProjectionCalibration:
    return ProjectionCalibration(((0, 0), (1, 0), (1, 1), (0, 1)), ((0, .7), (1, .7)), pad_length_cm=120.1, pad_width_cm=34)


def _install_detection_stubs(monkeypatch, measurements: list[ProjectionMeasurement]) -> None:
    monkeypatch.setattr(module, "detect_takeoff_candidate", lambda *_args, **_kwargs: TakeoffCandidate(2, .96, 1.0, 0, 160_000_000, (1, 2, 3)))
    monkeypatch.setattr(module, "decode_packet", lambda _packet: np.zeros((100, 100, 3), np.uint8))
    monkeypatch.setattr(module, "estimate_foot_polygon", lambda *_args, **_kwargs: FootEstimate(((30, 40), (55, 40), (55, 60), (30, 60)), .95))
    values = iter(measurements)
    monkeypatch.setattr(module, "measure_projected_foot", lambda *_args, **_kwargs: next(values))


def _measurement(distance: float, uncertainty: float = .3, confidence: float = .95) -> ProjectionMeasurement:
    status = "clear" if distance > uncertainty else ("over" if distance < -uncertainty else "touching")
    return ProjectionMeasurement(((0, 0), (1, 0), (1, 1)), distance, uncertainty, status, (0, 0), (0, 0), confidence)


def test_temporal_consensus_can_advise_valid(monkeypatch) -> None:
    _install_detection_stubs(monkeypatch, [_measurement(2.0), _measurement(1.8), _measurement(2.2)])
    result = analyse_attempt(_packets(), 80_000_000, (.1, .1, .8, .8), _calibration())
    assert result.status is AdvisoryStatus.VALID
    assert result.confidence >= .82


def test_temporal_consensus_can_advise_foul(monkeypatch) -> None:
    _install_detection_stubs(monkeypatch, [_measurement(-1.5), _measurement(-1.2), _measurement(.1)])
    result = analyse_attempt(_packets(), 80_000_000, (.1, .1, .8, .8), _calibration())
    assert result.status is AdvisoryStatus.FOUL
    assert result.signed_clearance_cm is not None and result.signed_clearance_cm < 0


def _analyse_shoe(monkeypatch, changes, *, candidate=None, reverse_area=False, flip_sides=False):
    packets = _packets(25)
    background = np.full((120, 200, 3), (55, 85, 145), np.uint8)
    background[18:103, 30:136] = (220, 220, 205)
    background[18:103, 136:158] = (51, 53, 56)
    frames = [background.copy() for _ in packets]
    for index, change in changes.items():
        change(frames[index])
    monkeypatch.setattr(module, "decode_packet", lambda packet: frames[packet.seq])
    calibration = ProjectionCalibration(
        ((.15, .15), (.68, .15), (.68, .85), (.15, .85)),
        ((.68, .15), (.68, .85)),
        legal_side_flipped=flip_sides,
    )
    area = ((.68, .15), (.79, .15), (.79, .85), (.68, .85))
    if reverse_area:
        area = (area[2], area[0], area[3], area[1])
    return analyse_attempt(
        packets, packets[12].timestamp_ns, (0, 0, 1, 1), calibration,
        before_seconds=.28, after_seconds=.2, foul_area=area, candidate=candidate,
    )


def _shoe(toe):
    def draw(frame):
        cv2.ellipse(frame, (toe - 23, 57), (23, 10), 0, 0, 360, (44, 192, 230), cv2.FILLED)
    return draw


def test_foul_area_confirms_shoe_contact_across_adjacent_frames(monkeypatch) -> None:
    result = _analyse_shoe(monkeypatch, {12: _shoe(149), 13: _shoe(149)}, reverse_area=True)
    assert result.status is AdvisoryStatus.FOUL
    assert result.clear_evidence
    assert result.frame_index == 12


def test_confirmed_foul_side_includes_shoe_beyond_the_marker_band(monkeypatch) -> None:
    changes = {12: _shoe(188), 13: _shoe(188)}
    assert _analyse_shoe(monkeypatch, changes).status is AdvisoryStatus.FOUL
    assert _analyse_shoe(monkeypatch, changes, flip_sides=True).status is AdvisoryStatus.VALID


def test_valid_shoe_does_not_inherit_the_dark_strip(monkeypatch) -> None:
    def damaged(frame):
        _shoe(125)(frame)
        frame[21:101, 135:143] = (225, 225, 225)

    result = _analyse_shoe(monkeypatch, {12: damaged, 13: damaged})
    assert result.status is AdvisoryStatus.VALID
    assert result.frame_index == 12


def test_empty_strip_shadow_or_single_codec_fragment_requires_review(monkeypatch) -> None:
    def shadow(frame):
        frame[34:71, 45:166] //= 2

    for changes in ({}, {12: shadow, 13: shadow}, {12: _shoe(149)}):
        result = _analyse_shoe(monkeypatch, changes)
        assert result.status is AdvisoryStatus.REVIEW
        assert not result.clear_evidence
        assert result.frame_index == 12


def test_advisory_can_select_earlier_visible_plant_for_late_event(monkeypatch) -> None:
    result = _analyse_shoe(monkeypatch, {9: _shoe(125), 10: _shoe(125)})
    assert result.status is AdvisoryStatus.VALID
    assert result.frame_index == 9


def test_manual_assist_keeps_chosen_frame_and_ignores_later_crossing(monkeypatch) -> None:
    candidate = TakeoffCandidate(12, .41, 1.0, 0, 800_000_000, (11, 12, 14))
    result = _analyse_shoe(
        monkeypatch, {11: _shoe(125), 12: _shoe(125), 14: _shoe(149), 15: _shoe(149)},
        candidate=candidate,
    )
    assert result.status is AdvisoryStatus.VALID
    assert result.frame_index == 12


def test_uncertain_edge_is_review(monkeypatch) -> None:
    _install_detection_stubs(monkeypatch, [_measurement(.1), _measurement(-.1), _measurement(.2)])
    result = analyse_attempt(_packets(), 80_000_000, (.1, .1, .8, .8), _calibration())
    assert result.status is AdvisoryStatus.REVIEW


def test_missing_candidate_falls_back_to_target_frame(monkeypatch) -> None:
    monkeypatch.setattr(module, "detect_takeoff_candidate", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(module, "decode_packet", lambda _packet: np.zeros((100, 100, 3), np.uint8))
    packets = _packets(7)
    result = analyse_attempt(packets, packets[4].timestamp_ns, (.1, .1, .8, .8), _calibration())
    assert result.status is AdvisoryStatus.REVIEW
    assert result.frame_index == 4


def test_live_gate_metrics_are_quiet_without_change_and_active_near_line() -> None:
    previous = np.zeros((80, 120, 3), np.uint8)
    current = previous.copy()
    quiet, _ = AutomaticTakeoffMonitor._metrics(previous, current, ((60, 0), (60, 80)))
    current[30:55, 50:72] = 255
    active, proximity = AutomaticTakeoffMonitor._metrics(previous, current, ((60, 0), (60, 80)))
    assert quiet == 0
    assert active > .01
    assert proximity > .5


def test_live_gate_emits_for_short_strong_takeoff() -> None:
    events = []
    monitor = AutomaticTakeoffMonitor(events.append, width=120, sample_hz=30, cooldown_seconds=.5)
    monitor.start()
    try:
        base = np.zeros((80, 120, 3), np.uint8)
        timestamp = 0
        for _ in range(6):
            monitor.offer(base, timestamp, (0, 0, 1, 1), ((.5, 0), (.5, 1)), enabled=True)
            timestamp += 40_000_000
            time.sleep(.04)
        moving = base.copy()
        moving[25:60, 48:78] = 255
        monitor.offer(moving, timestamp, (0, 0, 1, 1), ((.5, 0), (.5, 1)), enabled=True)
        timestamp += 40_000_000
        time.sleep(.04)
        for _ in range(4):
            monitor.offer(moving, timestamp, (0, 0, 1, 1), ((.5, 0), (.5, 1)), enabled=True)
            timestamp += 40_000_000
            time.sleep(.04)
        deadline = time.monotonic() + .5
        while not events and time.monotonic() < deadline:
            time.sleep(.01)
        assert len(events) == 1
        assert events[0].confidence > .5
        assert events[0].timestamp_ns == 240_000_000
    finally:
        monitor.stop()
