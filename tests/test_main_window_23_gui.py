from __future__ import annotations

import tkinter as tk
from types import SimpleNamespace

from src.config import AppConfig, save_config
from src.automatic_takeoff import AdvisoryStatus, AutomaticAdvisory, TakeoffEvent
from src.main_window import MainWindow
from src.models import AttemptDecision, AttemptState
from src.playback import PlaybackMode
from src.top_view_projection import ProjectionCalibration


def _config(tmp_path) -> tuple[AppConfig, object]:
    config = AppConfig()
    config.camera.source_type = "synthetic"
    config.camera.width, config.camera.height, config.camera.fps = 320, 180, 60
    config.buffer.duration_seconds, config.buffer.max_memory_mb = 2, 256
    config.attempts.pre_seconds, config.attempts.post_seconds = .2, .1
    config.attempts.cache_directory = "cache"
    config.export.directory = "exports"
    config.competition.enabled = True
    config.competition.boys_competitors = 2
    config.competition.girls_enabled = False
    config.competition.default_attempts_per_competitor = 2
    config.competition.require_decision_before_continue = False
    config.competition.auto_advance_on_attempt_complete = True
    config.shuttle.enabled = False
    config.display.window_geometry = "1050x680"
    path = tmp_path / "config.json"
    save_config(config, path)
    return config, path


def test_not_decided_attempt_does_not_block_next_freeze(tmp_path):
    config, path = _config(tmp_path)
    root = tk.Tk()
    app = MainWindow(root, config, path)
    result = {}

    root.after(450, app.toggle_freeze)
    root.after(820, app.toggle_freeze)  # same Space action: return Live

    def second_freeze():
        result["athlete_after_first"] = app.competition.current_competitor()
        app.toggle_freeze()

    def inspect():
        attempts = app.attempts.attempts()
        result["attempts"] = attempts
        result["current_attempt"] = app.playback.attempt_id
        app.close()

    root.after(1050, second_freeze)
    root.after(1450, inspect)
    root.after(6000, lambda: root.destroy() if root.winfo_exists() else None)
    root.mainloop()

    assert result["athlete_after_first"] == 2
    assert len(result["attempts"]) == 2
    assert result["attempts"][0].decision is AttemptDecision.NOT_DECIDED
    assert result["attempts"][0].rotation_completed is True
    assert result["attempts"][1].competitor_number == 2
    assert result["current_attempt"] == result["attempts"][1].attempt_id


def test_pin_without_roster_and_evidence_failure_keeps_review(tmp_path, monkeypatch):
    config, path = _config(tmp_path)
    root = tk.Tk()
    app = MainWindow(root, config, path)
    monkeypatch.setattr(app.competition, "assignment_for_current", lambda _attempts: None)
    original = app._save_evidence
    observations = []

    def run():
        if app.buffer.newest() is None:
            root.after(40, run)
            return
        app.toggle_freeze()
        attempt = app.attempts.get_attempt(app.playback.attempt_id)
        observations.append((attempt.competitor_number, attempt.retain_until_deleted))
        def fail(*_args):
            raise OSError("test storage failure")
        monkeypatch.setattr(app, "_save_evidence", fail)
        observations.append((app.mark_decision(AttemptDecision.FOUL), app.playback.mode,
                             app.adjudication.get_for_attempt(attempt).verdict))
        monkeypatch.setattr(app, "_save_evidence", original)
        app._paint_frozen_replay(synchronous=True)
        observations.append((app.mark_decision(AttemptDecision.REVIEW), app.playback.mode))
        app.close()

    root.after(450, run)
    root.after(7000, app.close)
    root.mainloop()
    assert observations == [(0, True), (False, PlaybackMode.ATTEMPT, "Not decided"),
                            (True, PlaybackMode.ATTEMPT)]


def test_freeze_opens_recent_automatic_pin_and_late_advice_cannot_reopen_replay(tmp_path):
    config, path = _config(tmp_path)
    config.takeoff_assist.automatic_post_action = "smart"
    config.takeoff_assist.automatic_foul_sound = False
    root = tk.Tk()
    app = MainWindow(root, config, path)
    result = {}

    def exercise():
        attempt = app.attempts.create_attempt(competitor_group="Boys", competitor_number=1,
                                              competitor_attempt_number=1, select=False)
        if attempt is None:
            root.after(100, exercise)
            return
        app._selected_action_attempt_id = attempt.attempt_id
        app._automatic_analysis_ids.add(attempt.attempt_id)
        app.freeze_button.invoke()
        result["opened"] = app.playback.attempt_id == attempt.attempt_id
        result["attempts"] = len(app.attempts.attempts())
        app.freeze_button.invoke()
        app._handle_automatic_takeoff_result(
            attempt.attempt_id, AutomaticAdvisory(AdvisoryStatus.FOUL, .9, 0, None, None, "test", 0.0),
        )
        result["mode"] = app.playback.mode
        result["advisory"] = app.attempts.get_attempt(attempt.attempt_id).automatic_advisory
        app.close()

    root.after(650, exercise)
    root.after(6000, lambda: root.destroy() if root.winfo_exists() else None)
    root.mainloop()
    assert result == {"opened": True, "attempts": 1, "mode": PlaybackMode.LIVE, "advisory": "foul"}


def test_detection_during_review_retains_independent_pin(tmp_path, monkeypatch):
    config, path = _config(tmp_path)
    config.general.onboarding_completed = True
    root = tk.Tk()
    app = MainWindow(root, config, path)
    app._startup_calibration_opened = True
    result = {}

    def freeze():
        if len(app.buffer) < 10:
            root.after(100, freeze)
            return
        app.toggle_freeze()
        root.after(450, detect)

    def detect():
        active_id = app.playback.attempt_id
        index = app.playback.attempt_frame_index
        athlete = app.competition.current_competitor()
        app.config.takeoff_assist.enabled = True
        app.config.takeoff_assist.automatic_monitor_enabled = True
        app._takeoff_assist_entitled = True
        app._automatic_calibration_suspect = False
        app._automatic_events_after_ns = 0
        calibration = ProjectionCalibration(((.2, .2), (.8, .2), (.8, .8), (.2, .8)), ((.5, .2), (.5, .8)))
        monkeypatch.setattr(app, "_stored_top_view_calibration", lambda *_: calibration)
        monkeypatch.setattr(app, "_start_automatic_takeoff_analysis", lambda *_: None)
        app._handle_automatic_takeoff_event(TakeoffEvent(app.buffer.newest().timestamp_ns, .95))
        pending = app.attempts.get_attempt(app._latest_automatic_pin_id)
        if pending is None:
            result["pending_missing"] = True
            app.close()
            return
        app._handle_automatic_takeoff_result(pending.attempt_id,
            AutomaticAdvisory(AdvisoryStatus.FOUL, .99, 0, None, None, "test", 0.0))
        result.update(active_unchanged=(app.playback.attempt_id, app.playback.attempt_frame_index) == (active_id, index),
                      athlete_unchanged=app.competition.current_competitor() == athlete,
                      pending_unassigned=pending.competitor_number == 0,
                      pending_verdict=app.adjudication.get_for_attempt(pending).verdict,
                      pending_retained=pending.retain_until_deleted)
        app.close()

    root.after(650, freeze)
    root.after(6000, app.close)
    root.mainloop()
    assert result == {"active_unchanged": True, "athlete_unchanged": True,
                      "pending_unassigned": True, "pending_verdict": "Not decided", "pending_retained": True}


def test_freeze_keeps_current_cell_and_live_advances_board(tmp_path):
    config, path = _config(tmp_path)
    root = tk.Tk(); app = MainWindow(root, config, path); result = {}

    root.after(450, app.toggle_freeze)

    def inspect_frozen():
        projection = app._board_next_assignment
        result["projection"] = (projection.competitor_number, projection.attempt_number) if projection else None
        result["board_cell"] = (app.competition_board._active_athlete, app.competition_board._active_attempt)
        app.return_live()

    def inspect_live():
        result["current_athlete"] = app.competition.current_competitor()
        result["live_board_cell"] = (app.competition_board._active_athlete, app.competition_board._active_attempt)
        result["projection_after_live"] = app._board_next_assignment
        app.close()

    root.after(850, inspect_frozen)
    root.after(1100, inspect_live)
    root.after(6000, lambda: root.destroy() if root.winfo_exists() else None)
    root.mainloop()

    assert result["projection"] == (2, 1)
    assert result["board_cell"] == (1, 1)
    assert result["current_athlete"] == 2
    assert result["live_board_cell"] == (2, 1)
    assert result["projection_after_live"] is None


def test_blank_board_cell_can_receive_and_update_a_status_without_video(tmp_path):
    config, path = _config(tmp_path)
    root = tk.Tk(); app = MainWindow(root, config, path)
    try:
        current_before = app.competition.current_competitor()
        app._mark_empty_cell_from_board(2, 2, AttemptDecision.FOUL)
        attempts = [
            attempt for attempt in app.attempts.attempts()
            if attempt.competitor_number == 2 and attempt.competitor_attempt_number == 2
        ]
        assert len(attempts) == 1
        assert attempts[0].decision is AttemptDecision.FOUL
        assert attempts[0].frame_count == 0
        assert attempts[0].rotation_completed
        assert app.competition.current_competitor() == current_before

        app._mark_empty_cell_from_board(2, 2, AttemptDecision.VALID)
        updated = [
            attempt for attempt in app.attempts.attempts()
            if attempt.competitor_number == 2 and attempt.competitor_attempt_number == 2
        ]
        assert len(updated) == 1
        assert updated[0].decision is AttemptDecision.VALID
    finally:
        app.close(); root.mainloop()


def test_strict_decision_mode_can_still_block_return_live(tmp_path):
    config, path = _config(tmp_path)
    config.competition.require_decision_before_continue = True
    save_config(config, path)
    root = tk.Tk(); app = MainWindow(root, config, path); result = {}
    root.after(450, app.toggle_freeze)
    root.after(800, app.return_live)

    def inspect():
        result["attempt_id"] = app.playback.attempt_id
        result["athlete"] = app.competition.current_competitor()
        app.close()

    root.after(1100, inspect)
    root.after(6000, lambda: root.destroy() if root.winfo_exists() else None)
    root.mainloop()
    assert result["attempt_id"] is not None
    assert result["athlete"] == 1


def test_deleting_undecided_attempt_in_strict_mode_leaves_consistent_live_state(tmp_path, monkeypatch):
    config, path = _config(tmp_path)
    config.competition.require_decision_before_continue = True
    save_config(config, path)
    monkeypatch.setattr("src.main_window.ask_themed_yes_no", lambda *args, **kwargs: True)
    root = tk.Tk(); app = MainWindow(root, config, path); result = {}
    def freeze_when_ready():
        if len(app.buffer) >= 8:
            app.toggle_freeze()
            root.after(30, delete_when_ready)
        else:
            root.after(30, freeze_when_ready)

    def delete_when_ready():
        attempt = app.attempts.get_attempt(app.playback.attempt_id or -1)
        if attempt and attempt.state in {AttemptState.READY, AttemptState.ERROR}:
            app.delete_current_attempt()
            inspect()
        else:
            root.after(30, delete_when_ready)

    def inspect():
        result["attempts"] = app.attempts.attempts()
        result["mode"] = app.playback.mode
        result["attempt_id"] = app.playback.attempt_id
        result["athlete"] = app.competition.current_competitor()
        app.close()

    root.after(30, freeze_when_ready)
    root.after(8000, inspect)
    root.mainloop()
    assert result["attempts"] == []
    assert result["mode"].value == "LIVE"
    assert result["attempt_id"] is None
    assert result["athlete"] == 1


def test_judge_only_mode_hides_competition_board(tmp_path):
    config, path = _config(tmp_path)
    config.competition.enabled = False
    save_config(config, path)
    root = tk.Tk(); app = MainWindow(root, config, path)
    try:
        root.update_idletasks()
        assert not hasattr(app, "group_combo")
        assert not hasattr(app, "prev_athlete_button")
        assert not app.board_navigation.winfo_manager()
        assert app.side_notebook.tab(app.board_tab, "state") == "hidden"
        assert app.decision_frame.winfo_manager()
        assert app.valid_button.instate(["disabled"])
    finally:
        app.close(); root.mainloop()


def test_board_tab_owns_plain_arrows_and_enter_but_not_space(tmp_path):
    config, path = _config(tmp_path)
    root = tk.Tk(); app = MainWindow(root, config, path)
    activated = []
    try:
        app.competition_board.on_select_cell = lambda athlete, attempt: activated.append((athlete, attempt))
        app.side_notebook.select(app.board_tab)
        app.competition_board.focus_cell((1, 1))
        root.update()
        assert app.wizard_button.master is app.competition_strip
        assert app.competition_banner.master is app.competition_strip
        assert app._competition_board_keyboard_active()
        assert not hasattr(app, "special_result_button")
        assert app.hotkeys.bindtag in app.wizard_button.bindtags()

        def event(key, state=0):
            return SimpleNamespace(keysym=key, state=state, widget=app.wizard_button)
        assert not app.hotkeys._handle_override(event("Right"))
        assert app.competition_board._focused_cell == (1, 1)
        assert app.hotkeys._handle_override(event("Down"))
        assert app.competition_board._focused_cell == (2, 1)

        assert app.hotkeys._handle_override(event("Return"))
        assert activated == [(2, 1)]
        assert not app.hotkeys._handle_override(event("space"))
        assert activated == [(2, 1)]
        assert not app.hotkeys._handle_override(event("Right", state=0x0004))

        app.side_notebook.select(app.recordings_tab); root.update()
        assert not app.hotkeys._handle_override(event("Left"))
        assert app.competition_board._focused_cell == (2, 1)
    finally:
        app.close(); root.mainloop()

def test_header_menu_is_static_and_throttles_expensive_redraws(tmp_path):
    config, path = _config(tmp_path)
    config.performance.menu_throttle_enabled = True
    root = tk.Tk(); app = MainWindow(root, config, path)
    try:
        root.update_idletasks()
        menu_id = str(app.file_menu)
        normal_hz = app._effective_preview_hz()
        app._begin_menu_interaction()
        throttled_hz = app._effective_preview_hz()
        for _ in range(5):
            app._tick(); root.update_idletasks()
        assert str(app.file_menu) == menu_id
        native_menu = tk.Menu(root, tearoff=False)
        app.config.display.theme = "light"
        app._apply_theme()
        for option in ("background", "activebackground", "font"):
            assert app.file_menu.cget(option) == native_menu.cget(option)
        assert app.competition_menu.index(app._t("wizard.online.button")) >= 0
        assert app.replay_menu.index(app._t("menu.add_marker")) >= 0
        assert throttled_hz <= 15
        assert throttled_hz <= normal_hz
    finally:
        app.close(); root.mainloop()


def test_near_screen_geometry_is_maximized_instead_of_borderless_floating():
    assert MainWindow._geometry_nearly_fills_screen("1920x1009+0+0", 1920, 1080)
    assert not MainWindow._geometry_nearly_fills_screen("1360x820+100+80", 1920, 1080)
    assert not MainWindow._geometry_nearly_fills_screen("invalid", 1920, 1080)


def test_reviewing_an_old_cell_does_not_override_a_new_target_for_same_athlete(tmp_path):
    config, path = _config(tmp_path)
    root = tk.Tk(); app = MainWindow(root, config, path); result = {}
    def freeze():
        if len(app.buffer) < 8:
            root.after(30, freeze)
            return
        app.toggle_freeze()
        result["attempt_id"] = app.playback.attempt_id
        app._select_cell_from_board(1, 2)
        app.return_live()
        target = app.competition.assignment_for_current(app.attempts.attempts())
        result["target"] = (target.competitor_number, target.attempt_number)
        attempt = app.attempts.get_attempt(result["attempt_id"])
        result["retained"] = attempt is not None and app.attempts.get_frame(attempt.attempt_id, attempt.freeze_frame_index).frame_bgr is not None
        result["completed"] = attempt.rotation_completed
        app.close()
    root.after(40, freeze)
    root.after(8000, lambda: root.destroy() if root.winfo_exists() else None)
    root.mainloop()
    assert result["target"] == (1, 2)
    assert result["completed"]
    assert result["retained"]
