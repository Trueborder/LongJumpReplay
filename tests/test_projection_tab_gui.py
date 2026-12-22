import tkinter as tk
from copy import deepcopy

import pytest
from PIL import ImageTk

from src.automatic_takeoff import AdvisoryStatus, AutomaticAdvisory, TakeoffEvent
from src.athlete_timer import AthleteTimerState
from src.config import AppConfig
from src.main_window import MainWindow
from src.models import AttemptDecision, AttemptState
from src.playback import PlaybackMode
from src.top_view_projection import ProjectionCalibration


def _window(tmp_path):
    config = AppConfig()
    config.general.onboarding_completed = True
    config.camera.source_type = "synthetic"
    config.camera.width, config.camera.height, config.camera.fps = 320, 180, 60
    config.display.window_geometry = "1400x800"
    config.display.fullscreen = False
    config.competition.boys_competitors = 3
    config.competition.girls_enabled = False
    config.competition.auto_save_evidence = False
    config.takeoff_assist.enabled = False
    config.attempts.pre_seconds = .25
    config.attempts.post_seconds = .10
    config.shuttle.enabled = False
    root = tk.Tk()
    app = MainWindow(root, config, tmp_path / "config.json")
    app._startup_calibration_opened = True
    app._save_top_view_calibration(ProjectionCalibration(
        ((.40, .12), (.75, .12), (.75, .89), (.40, .89)), ((.62, .12), (.62, .89)),
        app._top_view_camera_signature(), 320, 180, 120.1, 34,
    ))
    return root, app


def test_projection_tab_follows_two_attempts_and_defers_the_displayed_frame(tmp_path, monkeypatch):
    import src.main_window as main_window
    from threading import Event

    allow_projection = Event()
    original_preview = main_window.build_projection_preview

    def preview(*args, **kwargs):
        kwargs["on_progress"](20)
        allow_projection.wait(12)
        return original_preview(*args, **kwargs)

    monkeypatch.setattr(main_window, "build_projection_preview", preview)
    root, app = _window(tmp_path)
    app.config.attempts.post_seconds = 10
    app.var_show_attempts.set(False)
    app.toggle_attempts_panel()
    app.view_menu.invoke(app._t("judge.projection_tab"))
    assert app.side_notebook.select() == str(app.projection_tab)
    thumbnail_requests = []
    monkeypatch.setattr(app.thumbnail_worker, "request", lambda *args: thumbnail_requests.append(args))
    observed = {}
    state = "start"
    initial_geometry = None
    stable_samples = 0

    def drive():
        nonlocal state, initial_geometry, stable_samples
        cached = app._projection_cached
        canvas = app.projection_canvas
        # Initial pane placement may still be settling before the first
        # Freeze. Measure stability from the first review through the next.
        if state != "start" and canvas.winfo_viewable():
            observed.setdefault("viewport_sizes", set()).add(canvas.winfo_geometry())
            observed.setdefault("viewport_trace", set()).add((state, canvas.winfo_geometry(), app.content_pane.sashpos(0)))
        if state == "start":
            geometry = (canvas.winfo_geometry(), app.content_pane.sashpos(0))
            stable_samples = stable_samples + 1 if geometry == initial_geometry else 0
            initial_geometry = geometry
        if state == "start" and len(app.buffer) >= 8 and stable_samples >= 3 and not app._window_interacting:
            app.freeze_button.invoke()
            first = app.attempts.get_attempt(1)
            app.attempts.set_automatic_advisory(1, "foul", .90, first.freeze_frame_index, None, None, "", "", 0.0)
            state = "first"
        elif state == "first" and not allow_projection.is_set():
            if app.projection_progress.winfo_viewable() and int(app.projection_progress.cget("value")) >= 20:
                observed["progress"] = True
                allow_projection.set()
        elif state == "first" and cached and cached[0][0] == 1 and len(cached[1].motion) > 1:
            preview = cached[1]
            offset = app._projection_motion_offset
            if offset is not None:
                motion_frame = preview.motion[offset]
                observed.setdefault("motion_frames", set()).add(motion_frame.frame_index)
                assert app.playback.attempt_frame_index == motion_frame.frame_index
                assert app._displayed_timestamp_ns == motion_frame.timestamp_ns
                assert app._projection_painted[0] == id(motion_frame.image)
                observed["judging_blocked_in_motion"] = app.review_button.instate(["disabled"])
                observed["recording_still_collecting"] = app.attempts.get_attempt(1).state is AttemptState.COLLECTING
                app.review_button.invoke()
            elif app.review_button.instate(["!disabled"]):
                observed["advisory"] = app.assist_advisory_var.get()
                observed["neutral_video_borders"] = all(
                    int(c.cget("highlightthickness")) == 1 and c.cget("highlightbackground") == app.palette["border"]
                    for c in (app.replay_canvas, app.live_canvas)
                )
                observed["review_name"] = app.competition_banner_var.get()
                observed["progress_hidden"] = not app.projection_progress.winfo_ismapped()
                observed["frame"], observed["timestamp"] = preview.frame_index, preview.timestamp_ns
                observed["restored_main"] = (
                    app._projection_painted[0] == id(preview.image)
                    and app.playback.attempt_frame_index == preview.frame_index
                    and app._displayed_timestamp_ns == preview.timestamp_ns
                )
                observed["controls_present"] = all(
                    button.winfo_manager() == "pack" for button in (app.valid_button, app.foul_button, app.review_button)
                )
                observed["one_control_row"] = app.freeze_button.winfo_rooty() == app.review_button.winfo_rooty()
                app.review_button.invoke()
                observed["review_pinned"] = app.playback.mode is PlaybackMode.ATTEMPT
                app.return_live()
                state = "second_freeze"
        elif state == "second_freeze" and app.playback.mode is PlaybackMode.LIVE:
            allow_projection.clear()
            app.freeze_button.invoke()
            # The first attempt already exercises automatic slow motion.
            # Keep the second on the selected frame to test pending rendering.
            app.step_frame(0)
            observed["quiet_loading"] = not app.projection_progress.winfo_manager()
            state = "second_loading"
        elif state == "second_loading":
            if app.projection_progress.winfo_viewable() and int(app.projection_progress.cget("value")) >= 20:
                observed["held_previous_frame"] = bool(canvas.itemcget(app._projection_canvas_image, "image"))
                allow_projection.set()
                state = "second"
        elif (state == "second" and cached and cached[0][0] == 2
              and app.valid_button.instate(["!disabled"])):
            app.valid_button.invoke()
            state = "inspect"
        elif state == "inspect" and app.playback.mode is PlaybackMode.LIVE:
            first, second = app.attempts.attempts()
            record = app.adjudication.get_for_attempt(first)
            observed["first"] = first.decision
            observed["second"] = second.decision
            observed["stored"] = (record.selected_frame_index, record.selected_frame_timestamp_ns)
            app.review_only.set(True)
            app._refresh_attempts()
            observed["queue"] = app.attempt_tree.get_children()
            app._open_attempt_from_board(first.attempt_id)
            observed["reopened"] = app.playback.attempt_frame_index
            observed["review_sync"] = (
                app.attempt_tree.selection(),
                app.competition_board._review_attempt_id,
                app.timeline.model.reference_ns,
                app.freeze_button.cget("style"),
            )
            observed["first_freeze"] = app._attempt_frame_timestamp(first, first.automatic_advisory_frame_index)
            observed["hidden_thumbnails"] = len(thumbnail_requests)
            app.side_notebook.select(app.recordings_tab)
            state = "recordings"
        elif state == "recordings" and thumbnail_requests:
            app.close()
            return
        root.after(40, drive)

    def timeout():
        observed["timeout"] = (state, app._projection_requested, app._projection_cached[0] if app._projection_cached else None,
                               app._projection_busy, app.projection_progress.cget("value"))
        allow_projection.set()
        app.close()

    root.after(280, drive)
    root.after(18000, timeout)
    root.mainloop()
    assert state == "recordings", (observed.get("timeout"), observed.keys())
    assert "Possible foul" in observed["advisory"] and "Detection score 90%" in observed["advisory"]
    assert observed["neutral_video_borders"] and observed["review_pinned"]
    assert observed["review_name"] == "Athlete #1"
    assert observed["first"] is AttemptDecision.REVIEW
    assert observed["second"] is AttemptDecision.VALID
    assert observed["stored"] == (observed["frame"], observed["timestamp"])
    assert observed["queue"] == ("1",)
    assert observed["reopened"] == observed["frame"]
    assert observed["controls_present"] and observed["one_control_row"]
    assert observed["quiet_loading"] and observed["held_previous_frame"]
    assert len(observed["viewport_sizes"]) == 1, observed["viewport_trace"]
    assert observed["review_sync"] == (("1",), 1, observed["first_freeze"], "Primary.TButton")
    assert observed["progress"] and observed["progress_hidden"]
    assert observed["judging_blocked_in_motion"] and observed["restored_main"]
    assert observed["recording_still_collecting"]
    assert observed["hidden_thumbnails"] == 0
    assert thumbnail_requests
    assert min(observed["motion_frames"]) < observed["frame"] < max(observed["motion_frames"])


def test_auto_advisory_never_records_verdict_or_switches_active_review(tmp_path, monkeypatch):
    root, app = _window(tmp_path)
    app.config.takeoff_assist.enabled = True
    app.config.takeoff_assist.automatic_monitor_enabled = True
    app.config.takeoff_assist.automatic_verdicts = True
    app.config.takeoff_assist.automatic_foul_sound = False
    app.config.athlete_timer.start_on_return_live = True
    app.athlete_timer.set_duration(47)
    app._takeoff_assist_entitled = True
    # Deliver capture and analysis events explicitly against real buffered synthetic frames.
    monkeypatch.setattr(app.automatic_takeoff, "offer", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(app, "_start_automatic_takeoff_analysis", lambda *_args: None)
    observed = {}

    def detect():
        packet = app.buffer.newest()
        app._handle_automatic_takeoff_event(TakeoffEvent(packet.timestamp_ns, .9))
        return app.attempts.attempts()[-1]

    def advise(attempt, status):
        index = max(0, attempt.freeze_frame_index - 1)
        app._handle_automatic_takeoff_result(attempt.attempt_id, AutomaticAdvisory(
            status, .9, index, None, None, "test advisory", 0.0, clear_evidence=True,
        ))
        return index

    def run_live():
        if app.buffer.newest() is None:
            root.after(60, run_live)
            return
        first = detect()
        index = advise(first, AdvisoryStatus.VALID)
        record = app.adjudication.get_for_attempt(first)
        observed["auto"] = (record.verdict_source, record.verdict, record.selected_frame_index, record.selected_frame_timestamp_ns)
        observed["exact"] = (index, app.attempts.get_frame(first.attempt_id, index).timestamp_ns)
        observed["first_live"] = app.playback.mode is PlaybackMode.LIVE
        app.toggle_freeze()
        observed["before_release"] = app.competition.current_competitor()
        app.return_live()
        observed["next"] = app.competition.current_competitor()
        timer = app.athlete_timer.snapshot()
        observed["timer_started"] = (timer.state, timer.remaining_seconds)
        app.toggle_freeze()
        manual = app.attempts.get_attempt(app.playback.attempt_id)
        timestamp = max(manual.freeze_timestamp_ns + 1, app._automatic_events_after_ns)
        app._handle_automatic_takeoff_event(TakeoffEvent(timestamp, .9))
        observed["same_jump"] = len(app.attempts.attempts()) == 2 and manual.attempt_id in app._automatic_analysis_ids
        root.after(550, run_frozen)

    def run_frozen():
        previous_id = app.playback.attempt_id
        previous_frame = app.playback.attempt_frame_index
        detected = detect()
        index = advise(detected, AdvisoryStatus.FOUL)
        observed["preserved"] = previous_id != detected.attempt_id and app.playback.attempt_id == previous_id
        observed["selected_frame"] = app.playback.attempt_frame_index == previous_frame
        observed["older"] = app.attempts.get_attempt(previous_id).decision
        observed["frozen"] = app.attempts.get_attempt(detected.attempt_id).decision
        observed["assigned"] = detected.competitor_number
        app._paint_frozen_replay(synchronous=True)
        app.mark_decision(AttemptDecision.VALID)
        observed["manual"] = (app.playback.mode, app.attempts.get_attempt(previous_id).decision)
        app.close()

    root.after(350, run_live)
    root.after(8000, app.close)
    root.mainloop()
    assert observed["auto"] == ("", AttemptDecision.NOT_DECIDED.value, None, 0)
    assert observed["first_live"] and observed["before_release"] == 1 and observed["next"] == 1
    assert observed["timer_started"] == (AthleteTimerState.RUNNING, 47)
    assert observed["same_jump"] and observed["preserved"] and observed["selected_frame"]
    assert observed["older"] is AttemptDecision.NOT_DECIDED
    assert observed["frozen"] is AttemptDecision.NOT_DECIDED
    assert observed["assigned"] == 0
    assert observed["manual"] == (PlaybackMode.LIVE, AttemptDecision.VALID)

@pytest.mark.parametrize(("automatic", "judging", "status", "clear_evidence"), [
    (False, True, AdvisoryStatus.VALID, True),
    (True, False, AdvisoryStatus.FOUL, True),
    (True, True, AdvisoryStatus.REVIEW, False),
    (True, True, AdvisoryStatus.FOUL, False),
])
def test_auto_detect_advisory_keeps_live_and_never_records_verdict(tmp_path, automatic, judging, status, clear_evidence):
    root, app = _window(tmp_path)
    app.config.takeoff_assist.automatic_verdicts = automatic
    app.config.competition.decision_controls_enabled = judging
    app.config.takeoff_assist.automatic_foul_sound = False
    results = []

    def run():
        attempt = app.attempts.create_attempt(competitor_group="Boys", competitor_number=1,
                                              competitor_attempt_number=1, select=False)
        if attempt is None:
            root.after(100, run)
            return
        app._latest_automatic_pin_id = attempt.attempt_id
        app._automatic_analysis_ids.add(attempt.attempt_id)
        app._handle_automatic_takeoff_result(attempt.attempt_id, AutomaticAdvisory(
            status, .9, attempt.freeze_frame_index, None, None, "test advisory", 0.0, clear_evidence=clear_evidence,
        ))
        attempt = app.attempts.get_attempt(attempt.attempt_id)
        results.append((app.playback.mode, attempt.decision, attempt.automatic_advisory))
        app.return_live()
        results.append((app.playback.mode, app.athlete_timer.snapshot().state))
        app.close()

    root.after(300, run)
    root.after(6000, app.close)
    root.mainloop()
    assert results == [
        (PlaybackMode.LIVE, AttemptDecision.NOT_DECIDED, status.value),
        (PlaybackMode.LIVE, AthleteTimerState.READY),
    ]

def test_projection_navigation_interrupts_slomo_and_judges_the_shared_cursor(tmp_path, monkeypatch):
    from src import projection_preview

    prepared = []
    original_prepare = projection_preview.prepare_board_evidence_renderer

    def prepare(*args, **kwargs):
        prepared.append(True)
        return original_prepare(*args, **kwargs)

    monkeypatch.setattr(projection_preview, "prepare_board_evidence_renderer", prepare)
    root, app = _window(tmp_path)
    app.view_menu.invoke(app._t("judge.projection_tab"))
    observed = {}
    state = "start"

    def drive():
        nonlocal state
        cached = app._projection_cached
        if app.projection_canvas.winfo_viewable() and app._projection_photo is not None:
            bounds = app.projection_canvas.bbox(app._projection_canvas_image)
            observed.setdefault("image_bounds", set()).add(bounds)
        if state in {"step", "seek"}:
            observed["cursor"] = (app.playback.attempt_frame_index, app._displayed_timestamp_ns,
                                  cached[1].frame_index if cached else None, cached[1].timestamp_ns if cached else None)
        if state == "start" and len(app.buffer) >= 12:
            app.step_frame(-1)
            assert app.playback.mode is PlaybackMode.LIVE
            app.toggle_freeze()
            state = "motion"
        elif state == "motion" and app._projection_motion_offset is not None and app.playback.attempt_frame_index > 0:
            previous = app.playback.attempt_frame_index
            app.step_frame(-1)
            observed["stepped_index"] = previous - 1
            assert app._projection_motion_job is None
            state = "step"
        elif (state in {"step", "seek"} and cached and cached[0] == app._projection_requested
              and cached[1].image is not None and app._displayed_timestamp_ns == cached[1].timestamp_ns
              and app._projection_motion_offset is None):
            preview = cached[1]
            assert preview.frame_index == app.playback.attempt_frame_index
            assert app._projection_painted[0] == id(preview.image)
            if state == "step":
                assert preview.frame_index == observed["stepped_index"]
                attempt = app.attempts.get_attempt(app.playback.attempt_id)
                target = app.attempts.get_frame(attempt.attempt_id, attempt.freeze_frame_index)
                observed["seek_index"] = target.frame_index
                observed["prefetched"] = app._projection_frames.get(target.frame_index)
                assert observed["prefetched"] is not None
                app.seek_timeline(target.timestamp_ns)
                state = "seek"
            else:
                assert preview.frame_index == observed["seek_index"]
                assert preview.image is observed["prefetched"].image
                attempt = app.attempts.get_attempt(app.playback.attempt_id)
                app.foul_button.invoke()
                record = app.adjudication.get_for_attempt(attempt)
                observed["saved"] = (record.selected_frame_index, record.selected_frame_timestamp_ns)
                observed["expected"] = (preview.frame_index, preview.timestamp_ns)
                observed["live"] = app.playback.mode is PlaybackMode.LIVE
                observed["live_started_ns"] = app._displayed_timestamp_ns
                state = "live_fade"
        elif state == "live_fade" and app._projection_painted and app._projection_painted[-1] == 1.0:
            image = ImageTk.getimage(app._projection_photo).convert("RGB")
            channels = [channel.tobytes() for channel in image.split()]
            observed["grayscale"] = channels[0] == channels[1] == channels[2]
            assert app.next_frame_button.instate(["!disabled"])
            app.prev_frame_button.invoke()
            state = "live_step"
        elif state == "live_step" and cached and cached[0] == app._projection_requested:
            if cached[1].frame_index == observed["seek_index"] - 1:
                observed["isolated"] = (app.playback.mode is PlaybackMode.LIVE and app.timeline.model.is_live
                                        and app._displayed_timestamp_ns > observed["live_started_ns"])
                config = deepcopy(app.config)
                config.top_view_projection.grayscale_when_live = False
                app.apply_settings(config)
                observed["color_option"] = app._projection_painted[-1] == 0.0
                app.side_notebook.select(app.recordings_tab)
                app.step_frame(-1)
                observed["hidden"] = app._projection_live_index == observed["seek_index"] - 1
                state = "done"
                app.close()
                return
        root.after(30, drive)

    root.after(280, drive)
    root.after(8000, app.close)
    root.mainloop()
    assert state == "done", (state, observed.get("cursor"))
    assert observed["saved"] == observed["expected"]
    assert observed["live"]
    assert observed["grayscale"] and observed["color_option"]
    assert observed["isolated"] and observed["hidden"]
    assert len(observed["image_bounds"]) == 1, observed["image_bounds"]
    assert len(prepared) == 1
