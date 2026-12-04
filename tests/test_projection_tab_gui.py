import tkinter as tk

from src.automatic_takeoff import AdvisoryStatus, AutomaticAdvisory
from src.config import AppConfig
from src.main_window import MainWindow
from src.models import AttemptDecision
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
    config.competition.auto_return_live = True
    config.competition.auto_return_delay_seconds = .05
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


def test_projection_tab_follows_two_attempts_and_defers_the_displayed_frame(tmp_path):
    root, app = _window(tmp_path)
    app.side_notebook.select(app.projection_tab)
    observed = {}
    state = "start"

    def drive():
        nonlocal state
        cached = app._projection_cached
        if state == "start" and app.buffer.newest() is not None:
            app.freeze_button.invoke()
            state = "first"
        elif state == "first" and cached and cached[0][0] == 1 and cached[1].image is not None:
            observed["frame"], observed["timestamp"] = cached[1].frame_index, cached[1].timestamp_ns
            observed["visible"] = all(button.winfo_viewable() for button in (app.valid_button, app.foul_button, app.review_button))
            app.projection_buttons[AttemptDecision.REVIEW].invoke()
            state = "second_freeze"
        elif state == "second_freeze" and app.playback.mode is PlaybackMode.LIVE:
            app.freeze_button.invoke()
            state = "second"
        elif state == "second" and cached and cached[0][0] == 2 and cached[1].image is not None:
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


def test_automatic_valid_in_live_uses_thumbnail_and_waits_for_one_click(tmp_path):
    root, app = _window(tmp_path)
    observed = {}

    def create_pin():
        attempt = app.attempts.create_attempt(competitor_group="Boys", competitor_number=1,
                                              competitor_attempt_number=1, select=False)
        if attempt is None:
            root.after(60, create_pin)
            return
        app._latest_automatic_pin_id = attempt.attempt_id
        app._automatic_analysis_ids.add(attempt.attempt_id)
        app._handle_automatic_takeoff_result(attempt.attempt_id, AutomaticAdvisory(
            AdvisoryStatus.VALID, .9, attempt.freeze_frame_index, None, None, "test advisory", 0.0,
        ))
        root.after(60, confirm)

    def confirm():
        if not app.quick_judge.winfo_viewable():
            root.after(60, confirm)
            return
        observed["only_thumbnail"] = app._projection_cached[1].image is None
        observed["before"] = app.attempts.get_attempt(1).decision
        app.quick_judge_button.invoke()
        observed["after"] = app.attempts.get_attempt(1).decision
        observed["mode"] = app.playback.mode
        observed["next"] = app.competition.current_competitor()
        app.close()

    root.after(300, create_pin)
    root.after(8000, app.close)
    root.mainloop()
    assert observed == {
        "only_thumbnail": True, "before": AttemptDecision.NOT_DECIDED, "after": AttemptDecision.VALID,
        "mode": PlaybackMode.LIVE, "next": 2,
    }
