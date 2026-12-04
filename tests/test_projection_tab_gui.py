import tkinter as tk

from src.automatic_takeoff import AdvisoryStatus, AutomaticAdvisory, TakeoffEvent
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
    config.display.window_geometry = "1050x690"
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
        allow_projection.wait(3)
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

    def drive():
        nonlocal state
        cached = app._projection_cached
        if state == "start" and len(app.buffer) >= 8:
            app.freeze_button.invoke()
            state = "first"
        elif state == "first" and not allow_projection.is_set():
            if app.projection_progress.winfo_viewable() and int(app.projection_progress.cget("value")) == 20:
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
                observed["judging_blocked_in_motion"] = app.projection_buttons[AttemptDecision.REVIEW].instate(["disabled"])
                observed["recording_still_collecting"] = app.attempts.get_attempt(1).state is AttemptState.COLLECTING
                app.projection_buttons[AttemptDecision.REVIEW].invoke()
            elif app.projection_buttons[AttemptDecision.REVIEW].instate(["!disabled"]):
                observed["progress_hidden"] = not app.projection_progress.winfo_ismapped()
                observed["frame"], observed["timestamp"] = preview.frame_index, preview.timestamp_ns
                observed["restored_main"] = (
                    app._projection_painted[0] == id(preview.image)
                    and app.playback.attempt_frame_index == preview.frame_index
                    and app._displayed_timestamp_ns == preview.timestamp_ns
                )
                observed["visible"] = all(button.winfo_viewable() for button in (app.valid_button, app.foul_button, app.review_button))
                app.projection_buttons[AttemptDecision.REVIEW].invoke()
                state = "second_freeze"
        elif state == "second_freeze" and app.playback.mode is PlaybackMode.LIVE:
            app.freeze_button.invoke()
            state = "second"
        elif (state == "second" and cached and cached[0][0] == 2
              and app.projection_buttons[AttemptDecision.VALID].instate(["!disabled"])):
            app.projection_buttons[AttemptDecision.VALID].invoke()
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
            observed["hidden_thumbnails"] = len(thumbnail_requests)
            app.side_notebook.select(app.recordings_tab)
            state = "recordings"
        elif state == "recordings" and thumbnail_requests:
            app.close()
            return
        root.after(40, drive)

    root.after(40, drive)
    root.after(8000, app.close)
    root.mainloop()
    assert observed["first"] is AttemptDecision.REVIEW
    assert observed["second"] is AttemptDecision.VALID
    assert observed["stored"] == (observed["frame"], observed["timestamp"])
    assert observed["queue"] == ("1",)
    assert observed["reopened"] == observed["frame"]
    assert observed["visible"]
    assert observed["progress"] and observed["progress_hidden"]
    assert observed["judging_blocked_in_motion"] and observed["restored_main"]
    assert observed["recording_still_collecting"]
    assert observed["hidden_thumbnails"] == 0
    assert thumbnail_requests
    assert min(observed["motion_frames"]) < observed["frame"] < max(observed["motion_frames"])


def test_live_auto_valid_and_frozen_auto_switch_use_the_exact_attempt(tmp_path, monkeypatch):
    root, app = _window(tmp_path)
    app.config.takeoff_assist.enabled = True
    app.config.takeoff_assist.automatic_monitor_enabled = True
    app.config.takeoff_assist.automatic_foul_sound = False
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
            status, .9, index, None, None, "test advisory", 0.0,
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
        observed["live"] = app.playback.mode is PlaybackMode.LIVE
        observed["next"] = app.competition.current_competitor()
        app.toggle_freeze()
        manual = app.attempts.get_attempt(app.playback.attempt_id)
        timestamp = max(manual.freeze_timestamp_ns + 1, app._automatic_events_after_ns)
        app._handle_automatic_takeoff_event(TakeoffEvent(timestamp, .9))
        observed["same_jump"] = len(app.attempts.attempts()) == 2 and manual.attempt_id in app._automatic_analysis_ids
        root.after(550, run_frozen)

    def run_frozen():
        previous_id = app.playback.attempt_id
        detected = detect()
        index = advise(detected, AdvisoryStatus.VALID)
        observed["switched"] = previous_id != detected.attempt_id and app.playback.attempt_id == detected.attempt_id
        observed["selected_frame"] = app.playback.attempt_frame_index == index
        observed["older"] = app.attempts.get_attempt(previous_id).decision
        observed["frozen"] = app.attempts.get_attempt(detected.attempt_id).decision
        observed["assigned"] = detected.competitor_number
        app.foul_button.invoke()
        observed["manual"] = (app.playback.mode, app.attempts.get_attempt(detected.attempt_id).decision)
        app.close()

    root.after(350, run_live)
    root.after(8000, app.close)
    root.mainloop()
    assert observed["auto"] == ("auto_detect", AttemptDecision.VALID.value, *observed["exact"])
    assert observed["live"] and observed["next"] == 2
    assert observed["same_jump"] and observed["switched"] and observed["selected_frame"]
    assert observed["older"] is AttemptDecision.NOT_DECIDED
    assert observed["frozen"] is AttemptDecision.NOT_DECIDED
    assert observed["assigned"] == 3
    assert observed["manual"] == (PlaybackMode.LIVE, AttemptDecision.FOUL)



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
        if state == "start" and len(app.buffer) >= 12:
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
                app.projection_buttons[AttemptDecision.FOUL].invoke()
                record = app.adjudication.get_for_attempt(attempt)
                observed["saved"] = (record.selected_frame_index, record.selected_frame_timestamp_ns)
                observed["expected"] = (preview.frame_index, preview.timestamp_ns)
                observed["live"] = app.playback.mode is PlaybackMode.LIVE
                app.close()
                return
        root.after(30, drive)

    root.after(40, drive)
    root.after(8000, app.close)
    root.mainloop()
    assert observed["saved"] == observed["expected"]
    assert observed["live"]
    assert len(prepared) == 1
