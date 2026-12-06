import tkinter as tk
from dataclasses import replace
from types import SimpleNamespace

from src.models import AttemptDecision, TimelineModel
from src.theme import DARK
from src.timeline import ProfessionalTimeline, centered_window


def _model(playhead_ns: int) -> TimelineModel:
    second = 1_000_000_000
    return TimelineModel(
        start_ns=0,
        end_ns=30 * second,
        playhead_ns=playhead_ns,
        reference_ns=15 * second,
        freeze_ns=15 * second,
        markers_ns=(14 * second, 16 * second),
        available_start_ns=0,
        available_end_ns=30 * second,
        is_live=False,
        wall_start_ns=1_700_000_000_000_000_000,
        assist_start_ns=14 * second,
        assist_end_ns=16 * second,
        predicted_frame_ns=15_100_000_000,
        prediction_confidence=.82,
    )


def test_centered_window_keeps_playhead_exactly_in_middle():
    start, end = centered_window(12_345_678_900, 2.0)
    assert (start + end) // 2 == 12_345_678_900
    assert end - start == 2_000_000_000


def test_timeline_reuses_canvas_items_and_fixed_playhead(tmp_path):
    root = tk.Tk()
    root.geometry("1000x180")
    timeline = ProfessionalTimeline(root, DARK, lambda _ts: None)
    timeline.pack(fill="both", expand=True)
    root.update()

    timeline.set_model(_model(15_000_000_000))
    root.update_idletasks()
    item_count = len(timeline.find_all())
    assert "help" not in timeline._items  # Guidance lives below the canvas and cannot be clipped.
    assert timeline.coords(timeline._items["focus_band"])
    assert timeline.itemcget(timeline._items["assist_band"], "state") == "normal"
    assert timeline.itemcget(timeline._items["confidence_band"], "state") == "normal"
    assert timeline.itemcget(timeline._items["prediction_line"], "state") == "normal"
    assert timeline.itemcget(timeline._items["overview_assist"], "state") == "normal"
    assert timeline.itemcget(timeline._items["overview_prediction"], "state") == "normal"
    assert "82%" in timeline.itemcget(timeline._items["prediction_label"], "text")
    assert timeline.itemcget(timeline._items["record_start_label"], "text").count(":") == 2
    first_x = timeline.coords(timeline._items["fixed_playhead"])[0]

    for i in range(120):
        timeline.set_model(_model(15_000_000_000 + i * 8_333_333))
        root.update_idletasks()

    assert len(timeline.find_all()) == item_count
    second_x = timeline.coords(timeline._items["fixed_playhead"])[0]
    assert abs(first_x - second_x) < 0.01
    assert abs(second_x - timeline.winfo_width() / 2) < 0.01
    root.destroy()


def test_timeline_zoom_is_logarithmic_and_commits_only_on_release():
    root = tk.Tk()
    root.geometry("1000x180")
    committed = []
    timeline = ProfessionalTimeline(root, DARK, lambda _ts: None, on_zoom_commit=committed.append)
    timeline.pack(fill="both", expand=True)
    root.update()

    left, right = timeline._zoom_track_bounds()
    timeline._set_zoom_from_x(int(left))
    assert timeline.detail_seconds == 1.0
    timeline._set_zoom_from_x(int((left + right) / 2))
    assert 55 < timeline.detail_seconds < 66
    assert committed == []
    timeline._zoom_dragging = True
    timeline._on_release(None)
    assert len(committed) == 1
    timeline._set_zoom_from_x(int(right))
    assert timeline.detail_seconds == 3600.0
    root.destroy()


def test_timeline_suspension_coalesces_many_updates():
    root = tk.Tk()
    root.geometry("900x180")
    timeline = ProfessionalTimeline(root, DARK, lambda _ts: None)
    timeline.pack(fill="both", expand=True)
    root.update()

    timeline.set_render_suspended(True)
    for i in range(100):
        timeline.set_model(_model(15_000_000_000 + i * 8_333_333))
    assert timeline._dirty_while_suspended
    assert not timeline._render_pending

    timeline.set_render_suspended(False)
    root.update_idletasks()
    assert not timeline._dirty_while_suspended
    assert not timeline._render_pending
    root.destroy()


def test_capture_strip_browses_the_full_library_without_rebuilding_during_replay():
    root = tk.Tk()
    try:
        root.geometry("480x154")
        opened = []
        timeline = ProfessionalTimeline(root, DARK, lambda _ts: None, on_open_attempt=opened.append)
        timeline.pack(fill="both", expand=True)
        root.update()
        captures = tuple((index, AttemptDecision.VALID) for index in range(1, 41))
        timeline.set_attempts(captures, None)
        root.update_idletasks()
        left, _, capacity = timeline._attempt_strip_bounds()
        y = timeline.ATTEMPTS_TOP + 10
        assert timeline._attempt_offset == len(captures) - capacity

        def click(x):
            event = SimpleNamespace(x=x, y=y)
            timeline._on_press(event)
            timeline._on_release(event)
            root.update_idletasks()

        click(left + timeline.ATTEMPT_WIDTH - 2)
        click(left - 12)
        assert timeline._attempt_offset == len(captures) - capacity - 1
        timeline._on_wheel(SimpleNamespace(y=y, delta=120))
        root.update_idletasks()
        assert timeline._attempt_offset == len(captures) - capacity - 2
        start = SimpleNamespace(x=left + 8, y=y)
        finish = SimpleNamespace(x=start.x + timeline.ATTEMPT_WIDTH, y=y)
        timeline._on_press(start)
        timeline._on_drag(finish)
        timeline._on_release(finish)
        root.update_idletasks()
        assert timeline._attempt_offset == len(captures) - capacity - 3
        assert not opened
        click(left + 8)
        assert opened == [timeline._attempt_offset + 1]

        timeline.set_attempts(captures, 1)
        root.update_idletasks()
        assert timeline._attempt_offset == 0
        card, label = timeline._attempt_cards[0]
        assert timeline.itemcget(label, "text") == "▶ #01"
        assert timeline.itemcget(card, "outline") == DARK["accent"]
        items = timeline.find_all()
        strip_key = timeline._attempt_strip_key
        for i in range(20):
            timeline.set_model(_model(15_000_000_000 + i * 8_333_333))
            root.update_idletasks()
        assert timeline.find_all() == items
        assert timeline._attempt_strip_key is strip_key
    finally:
        root.destroy()


def test_detail_drag_moves_the_ruler_and_does_not_scrub_live():
    root = tk.Tk()
    try:
        root.geometry("1000x154")
        sought = []
        timeline = ProfessionalTimeline(root, DARK, sought.append, detail_window_seconds=4)
        timeline.pack(fill="both", expand=True)
        root.update()
        model = _model(15_000_000_000)
        press = SimpleNamespace(x=600, y=timeline.DETAIL_TOP + 14)
        drag = SimpleNamespace(x=640, y=press.y)
        timeline.set_model(model)
        timeline._on_press(press)
        root.update_idletasks()
        timeline._on_drag(drag)
        timeline._on_release(drag)
        root.update_idletasks()
        assert len(sought) == 2
        assert model.playhead_ns < sought[1] < sought[0]

        timeline.set_model(replace(model, is_live=True))
        timeline._on_press(press)
        timeline._on_drag(drag)
        timeline._on_release(drag)
        root.update_idletasks()
        assert len(sought) == 2
    finally:
        root.destroy()
