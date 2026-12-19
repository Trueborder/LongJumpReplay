import time
import tkinter as tk
from types import SimpleNamespace
from tkinter import ttk

from src.camera_devices import CameraDevice
from src.config import MIN_TIMELINE_HEIGHT, AppConfig, load_config, save_config
from src.i18n import Translator
from src.main_window import MainWindow
from src.playback import PlaybackMode
from src.status_strip import StatusStrip
from src.theme import LIGHT


def test_capture_warning_is_compact_for_the_status_row():
    app = object.__new__(MainWindow)
    app.translator = Translator("en")
    app.config = SimpleNamespace(camera=SimpleNamespace(fps=120))
    stats = SimpleNamespace(captured_frames=100, capture_fps=80.2, queue_drops=3, last_error="", target_fps=120)

    assert app._compact_capture_warning(stats) == "! Low FPS: 80/120 | Dropped frames: 3"


def test_file_playback_warning_uses_file_rate_even_with_higher_camera_setting():
    app = object.__new__(MainWindow)
    app.translator = Translator("en")
    app.config = SimpleNamespace(camera=SimpleNamespace(fps=120, source_type="file"))
    stats = SimpleNamespace(captured_frames=100, capture_fps=25.1, queue_drops=0, last_error="", target_fps=25)

    assert app._capture_quality_warning(stats) == ""
    assert app._compact_capture_warning(stats) == ""
    stats.capture_fps = 18.0
    assert app._compact_capture_warning(stats) == "! Low FPS: 18/25"


def test_takeoff_failure_notice_is_visible_only_for_the_active_frozen_attempt():
    root = tk.Tk()
    try:
        app = object.__new__(MainWindow)
        app.playback = SimpleNamespace(mode=PlaybackMode.ATTEMPT, attempt_id=7)
        app.assist_warning_var = tk.StringVar(root, value="")
        app.assist_warning_label = ttk.Label(root, textvariable=app.assist_warning_var)

        app._set_assist_warning(7)
        assert app.assist_warning_var.get() == "! Take-off Assist failed"
        assert app.assist_warning_label.winfo_manager() == "pack"

        app._clear_assist_warning()
        assert app.assist_warning_var.get() == ""
        assert not app.assist_warning_label.winfo_manager()
    finally:
        root.destroy()


def test_synthetic_cli_override_does_not_replace_saved_camera_source(tmp_path):
    config = AppConfig()
    config.camera.source_type = "synthetic"
    path = tmp_path / "config.json"
    app = object.__new__(MainWindow)
    app.config = config
    app.config_path = path
    app._persistent_camera_source_type = "camera"

    app._save_config_safely()

    assert app.config.camera.source_type == "synthetic"
    assert load_config(path).camera.source_type == "camera"


def test_main_window_closes_from_live_mode(tmp_path, monkeypatch):
    config = AppConfig()
    config.camera.source_type = 'synthetic'
    config.camera.width, config.camera.height, config.camera.fps = 320, 180, 120
    config.buffer.duration_seconds, config.buffer.max_memory_mb = 2, 256
    config.attempts.pre_seconds, config.attempts.post_seconds = .3, .2
    config.display.window_geometry = '1000x650'
    config.display.theme = 'dark'
    config.shuttle.enabled = False
    path = tmp_path / 'config.json'
    save_config(config, path)
    root = tk.Tk()
    app = MainWindow(root, config, path)
    monkeypatch.setattr(app, "_show_shutdown_dialog", lambda: (_ for _ in ()).throw(AssertionError("unexpected close dialog")))
    started = time.perf_counter()
    root.after(700, app.close)
    root.after(5500, lambda: root.destroy() if root.winfo_exists() else None)
    root.mainloop()
    assert time.perf_counter() - started < 5
    assert not app.capture.is_running
    assert all(getattr(app._shutdown_retention_plan, category) for category in
               ("metadata", "recordings", "exports", "frames", "diagnostics", "temporary"))


def test_merged_header_and_recording_actions_stay_visible(tmp_path):
    config = AppConfig()
    config.camera.source_type = "synthetic"
    config.camera.width, config.camera.height, config.camera.fps = 320, 180, 60
    config.buffer.duration_seconds, config.buffer.max_memory_mb = 2, 256
    config.display.window_geometry = "1000x650"
    config.display.theme = "dark"
    config.shuttle.enabled = False
    config.competition.enabled = True
    config.display.show_announcer_helper = True
    path = tmp_path / "config.json"
    save_config(config, path)
    root = tk.Tk()
    app = MainWindow(root, config, path)
    observed = {}

    def inspect_and_close():
        root.update_idletasks()
        panel_height = app.attempts_panel.winfo_height()
        observed["footer_mapped"] = app.attempts_footer.winfo_ismapped()
        observed["header"] = app.competition_strip.winfo_ismapped() and app.timer_frame.winfo_ismapped()
        observed["on_deck"] = app.rotation_context_var.get()
        observed["tabs"] = app.side_notebook.tabs()
        observed["footer_bottom"] = app.attempts_footer.winfo_y() + app.attempts_footer.winfo_height()
        observed["panel_height"] = panel_height
        app.close()

    root.after(700, inspect_and_close)
    root.after(5000, lambda: root.destroy() if root.winfo_exists() else None)
    root.mainloop()
    assert observed["footer_mapped"]
    assert observed["header"]
    assert "On deck" in observed["on_deck"]
    assert len(observed["tabs"]) == 3
    assert observed["footer_bottom"] <= observed["panel_height"]
    assert not app.capture.is_running


def test_main_window_closes_while_attempt_is_collecting(tmp_path):
    config = AppConfig()
    config.camera.source_type = 'synthetic'
    config.camera.width, config.camera.height, config.camera.fps = 320, 180, 120
    config.buffer.duration_seconds, config.buffer.max_memory_mb = 2, 256
    config.attempts.pre_seconds, config.attempts.post_seconds = .25, 2.0
    config.display.window_geometry = '1000x650'
    config.display.theme = 'light'
    config.shuttle.enabled = False
    path = tmp_path / 'config.json'
    save_config(config, path)
    root = tk.Tk()
    app = MainWindow(root, config, path)
    started = time.perf_counter()
    root.after(500, app.toggle_freeze)
    root.after(750, app.close)
    root.after(5500, lambda: root.destroy() if root.winfo_exists() else None)
    root.mainloop()
    assert time.perf_counter() - started < 5
    assert not app.capture.is_running


def test_multiple_attempts_can_be_selected_with_action_queue(tmp_path):
    config = AppConfig()
    config.camera.source_type = 'synthetic'
    config.camera.width, config.camera.height, config.camera.fps = 320, 180, 120
    config.buffer.duration_seconds, config.buffer.max_memory_mb = 2, 256
    config.attempts.pre_seconds, config.attempts.post_seconds = .15, .10
    config.display.window_geometry = '1000x650'
    config.shuttle.enabled = False
    path = tmp_path / 'config.json'
    save_config(config, path)
    root = tk.Tk()
    app = MainWindow(root, config, path)
    selected = []
    selection_deadline = time.perf_counter() + 5.0

    def first_freeze():
        app.toggle_freeze()

    def return_and_second_freeze():
        app.return_live()
        app.toggle_freeze()

    def select_previous():
        app.action_queue.put(('select_attempt', -1))

    def inspect_and_close():
        if app.playback.attempt_id != 1 and time.perf_counter() < selection_deadline:
            root.after(50, inspect_and_close)
            return
        selected.append(app.playback.attempt_id)
        app.close()

    root.after(450, first_freeze)
    root.after(900, return_and_second_freeze)
    root.after(1400, select_previous)
    root.after(1700, inspect_and_close)
    root.after(6000, lambda: root.destroy() if root.winfo_exists() else None)
    root.mainloop()
    assert len(app.attempts.attempts()) >= 2
    assert selected == [1]


def test_gui_attempt_marker_export_and_clean_shutdown(tmp_path):
    from src.models import AttemptState

    config = AppConfig()
    config.camera.source_type = 'synthetic'
    config.camera.width, config.camera.height, config.camera.fps = 320, 180, 120
    config.buffer.duration_seconds, config.buffer.max_memory_mb = 2, 256
    config.attempts.pre_seconds, config.attempts.post_seconds = .20, .10
    config.attempts.cache_directory = 'cache'
    config.export.directory = 'exports'
    config.display.window_geometry = '1000x650'
    config.display.theme = 'dark'
    config.shuttle.enabled = False
    path = tmp_path / 'config.json'
    save_config(config, path)
    root = tk.Tk()
    app = MainWindow(root, config, path)
    result = {}

    def freeze_first():
        app.toggle_freeze()

    def mark_and_export():
        app.add_marker()
        app.export_current_attempt()

    def second_attempt():
        app.return_live()
        app.toggle_freeze()

    def previous_attempt():
        app.action_queue.put(('select_attempt', -1))

    def inspect():
        attempts = app.attempts.attempts()
        result['count'] = len(attempts)
        result['selected'] = app.playback.attempt_id
        result['first'] = attempts[0] if attempts else None
        app.close()

    root.after(500, freeze_first)
    root.after(1300, mark_and_export)
    root.after(1900, second_attempt)
    root.after(2500, previous_attempt)
    root.after(3300, inspect)
    root.after(7500, lambda: root.destroy() if root.winfo_exists() else None)
    root.mainloop()

    assert result['count'] >= 2
    assert result['selected'] == 1
    first = result['first']
    assert first.markers
    assert first.state in {AttemptState.EXPORTED, AttemptState.READY}
    if first.state is AttemptState.EXPORTED:
        assert first.export_path and first.export_path.exists()
    assert not app.capture.is_running


def test_startup_respects_hidden_panes_and_can_restore_timeline(tmp_path):
    config = AppConfig()
    config.camera.source_type = 'synthetic'
    config.camera.width, config.camera.height, config.camera.fps = 320, 180, 60
    config.buffer.duration_seconds, config.buffer.max_memory_mb = 2, 256
    config.display.window_geometry = '1100x700'
    config.display.timeline_height = 150
    config.display.show_attempts_panel = False
    config.display.show_timeline = False
    config.display.show_status_bar = False
    config.display.show_live_preview = False
    config.competition.show_competition_board = False
    config.shuttle.enabled = False
    path = tmp_path / 'config.json'
    save_config(config, path)
    root = tk.Tk()
    app = MainWindow(root, config, path)
    sizes = {}

    def inspect_hidden():
        sizes["hidden_flags"] = (
            app.var_show_attempts.get(), app.var_show_board.get(), app.var_show_timeline.get(),
            app.var_show_live.get(), app.var_show_status.get(),
        )
        sizes["hidden_widgets"] = [app._attempts_pane_added, app._timeline_pane_added,
                                   bool(app.live_canvas.winfo_manager()), bool(app.status_bar.winfo_manager())]
        app.var_show_timeline.set(True)
        app.toggle_timeline()

    def inspect_visible():
        sizes["video"] = app.video_host.winfo_height()
        sizes["timeline"] = app.timeline_wrap.winfo_height()
        sizes["timeline_hint"] = app.timeline_hint_label.winfo_height()
        sizes["replay_width"] = app.replay_canvas.winfo_width()
        app.close()

    root.after(350, inspect_hidden)
    root.after(800, inspect_visible)
    root.after(5500, lambda: root.destroy() if root.winfo_exists() else None)
    root.mainloop()
    assert sizes["hidden_flags"] == (False, False, False, False, False)
    assert sizes["hidden_widgets"] == [False] * 4
    assert sizes["video"] > 250
    assert 95 <= sizes["timeline"] <= 125
    assert sizes["timeline_hint"] <= 2
    assert sizes["replay_width"] > 400


def test_withdrawn_startup_waits_for_real_geometry_before_positioning_timeline(tmp_path):
    config = AppConfig()
    config.camera.source_type = 'synthetic'
    config.camera.width, config.camera.height, config.camera.fps = 320, 180, 60
    config.buffer.duration_seconds, config.buffer.max_memory_mb = 2, 256
    config.display.window_geometry = '1100x700'
    config.display.timeline_height = 220
    config.shuttle.enabled = False
    path = tmp_path / 'config.json'
    save_config(config, path)
    root = tk.Tk(); root.withdraw()
    app = MainWindow(root, config, path)
    sizes = {}

    def inspect():
        sizes['video'] = app.video_host.winfo_height()
        sizes['timeline'] = app.timeline_wrap.winfo_height()
        app.close()

    root.deiconify()
    root.after(700, inspect)
    root.after(5500, lambda: root.destroy() if root.winfo_exists() else None)
    root.mainloop()
    assert sizes['video'] > 250
    assert 100 <= sizes['timeline'] <= 125


def test_applying_unchanged_settings_preserves_timeline_size(monkeypatch, tmp_path):
    config = AppConfig()
    config.camera.source_type = 'file'
    config.camera.file_path = str(tmp_path / 'missing-test-video.mp4')
    config.camera.width, config.camera.height, config.camera.fps = 320, 180, 60
    config.buffer.duration_seconds, config.buffer.max_memory_mb = 2, 256
    config.display.window_geometry = '1100x700'
    config.general.onboarding_completed = True
    config.shuttle.enabled = False
    monkeypatch.setattr(
        'src.settings_dialog.enumerate_camera_devices',
        lambda current: [CameraDevice(current, 'Current camera')],
    )
    path = tmp_path / 'config.json'
    save_config(config, path)
    root = tk.Tk()
    app = MainWindow(root, config, path)
    sizes = {}

    def apply_without_changes():
        root.update_idletasks()
        sizes['before'] = app.timeline_wrap.winfo_height()
        sizes['sash_before'] = app.media_pane.sashpos(0)
        dialog = app.open_settings()
        dialog.update_idletasks()
        dialog._apply(True)
        root.after(350, inspect)

    def inspect():
        root.update_idletasks()
        sizes['after'] = app.timeline_wrap.winfo_height()
        sizes['sash_after'] = app.media_pane.sashpos(0)
        app.close()

    root.after(700, apply_without_changes)
    root.after(5500, lambda: root.destroy() if root.winfo_exists() else None)
    root.mainloop()

    assert (sizes['after'], sizes['sash_after']) == (sizes['before'], sizes['sash_before'])


def test_exit_survives_an_out_of_range_timeline_sash(tmp_path):
    config = AppConfig()
    config.camera.source_type = 'synthetic'
    config.camera.width, config.camera.height, config.camera.fps = 320, 180, 60
    config.buffer.duration_seconds, config.buffer.max_memory_mb = 2, 256
    config.display.window_geometry = '1100x700'
    config.shuttle.enabled = False
    path = tmp_path / 'config.json'
    save_config(config, path)
    root = tk.Tk()
    app = MainWindow(root, config, path)

    def break_sash_then_close():
        app.media_pane.sashpos(0, 0)
        app.close()

    root.after(500, break_sash_then_close)
    root.after(5500, lambda: root.destroy() if root.winfo_exists() else None)
    root.mainloop()

    assert not app.capture.is_running


def test_showing_timeline_restores_a_usable_height(tmp_path):
    config = AppConfig()
    config.general.onboarding_completed = True
    config.camera.source_type = 'synthetic'
    config.camera.width, config.camera.height, config.camera.fps = 320, 180, 60
    config.buffer.duration_seconds, config.buffer.max_memory_mb = 2, 256
    config.display.window_geometry = '1100x700'
    config.shuttle.enabled = False
    path = tmp_path / 'config.json'
    save_config(config, path)
    root = tk.Tk()
    app = MainWindow(root, config, path)
    app._startup_calibration_opened = True
    result = {}

    def hide_then_show():
        app.var_show_timeline.set(False); app.toggle_timeline()
        app.config.display.timeline_height = 100
        app.var_show_timeline.set(True); app.toggle_timeline()
        inspect(time.monotonic() + 3)

    def inspect(deadline):
        height = app.timeline_wrap.winfo_height()
        if height < MIN_TIMELINE_HEIGHT and time.monotonic() < deadline:
            root.after(50, inspect, deadline)
            return
        result['height'] = height
        result['saved_height'] = app.config.display.timeline_height
        app.close()

    root.after(500, hide_then_show)
    root.after(5500, lambda: root.destroy() if root.winfo_exists() else None)
    root.mainloop()
    assert result['height'] >= MIN_TIMELINE_HEIGHT
    assert result['saved_height'] >= MIN_TIMELINE_HEIGHT


def test_window_interaction_suspends_expensive_redraws(tmp_path):
    config = AppConfig()
    config.camera.source_type = 'synthetic'
    config.camera.width, config.camera.height, config.camera.fps = 320, 180, 60
    config.buffer.duration_seconds, config.buffer.max_memory_mb = 2, 256
    config.display.window_geometry = '1000x650'
    config.shuttle.enabled = False
    path = tmp_path / 'config.json'
    save_config(config, path)
    root = tk.Tk()
    app = MainWindow(root, config, path)
    state = {}

    def inspect_suspended():
        app._begin_window_interaction()
        state['during'] = (
            app._window_interacting,
            app.replay_canvas._render_suspended,
            app.live_canvas._render_suspended,
            app.timeline._render_suspended,
        )
        app._end_window_interaction()
        state['after'] = (
            app._window_interacting,
            app.replay_canvas._render_suspended,
            app.live_canvas._render_suspended,
            app.timeline._render_suspended,
        )
        app.close()

    root.after(450, inspect_suspended)
    root.after(5500, lambda: root.destroy() if root.winfo_exists() else None)
    root.mainloop()

    assert state['during'] == (True, True, True, True)
    assert state['after'] == (False, False, False, False)


def test_idle_workspace_draws_video_and_timeline_when_a_source_arrives(monkeypatch, tmp_path):
    monkeypatch.setattr(MainWindow, "_start_camera_with_feedback", lambda *_: None)
    config = AppConfig()
    config.general.onboarding_completed = True
    config.shuttle.enabled = False
    config.camera.source_type = "synthetic"
    config.camera.width, config.camera.height, config.camera.fps = 320, 180, 60
    updates = []
    update_timeline = MainWindow._update_timeline

    def count_timeline_update(window):
        updates.append(True)
        update_timeline(window)

    monkeypatch.setattr(MainWindow, "_update_timeline", count_timeline_update)
    root = tk.Tk()
    app = MainWindow(root, config, tmp_path / "config.json")

    def run_for(milliseconds):
        root.after(milliseconds, root.quit)
        root.mainloop()

    try:
        run_for(350)
        updates.clear()
        run_for(300)
        assert not updates
        assert app.timeline.model is None
        assert str(root["menu"]) == str(app.menubar)

        app.capture.start()
        run_for(900)
        assert updates
        assert app.timeline.model is not None
        assert app._displayed_bgr is not None
        assert app.capture.is_running
    finally:
        app.close()
        root.mainloop()



def test_settings_fullscreen_applies_without_restarting_other_input(monkeypatch, tmp_path):
    config = AppConfig()
    config.camera.source_type = "synthetic"
    config.camera.width, config.camera.height, config.camera.fps = 320, 180, 60
    config.display.fullscreen = False
    root = tk.Tk()
    app = MainWindow(root, config, tmp_path / "config.json")
    app._startup_calibration_opened = True
    shuttle = app.shuttle
    calls = []

    def drive():
        dialog = app.open_settings()
        dialog._vars["fullscreen"].set(True)
        dialog._show_page("board_assist")
        dialog._vars["guide_enabled"].set(True)
        dialog._vars["guide_width"].set(4)
        dialog.apply_close_button.invoke()
        calls.append((bool(root.attributes("-fullscreen")), app.shuttle is shuttle))
        assert app.replay_canvas.guide_enabled and app.replay_canvas.guide_width_px == 4
        dialog = app.open_settings()
        dialog._vars["fullscreen"].set(False)
        dialog.apply_close_button.invoke()
        calls.append((bool(root.attributes("-fullscreen")), app.shuttle is shuttle))
        app.close()

    root.after(100, drive)
    root.after(5000, app.close)
    root.mainloop()
    assert calls == [(True, True), (False, True)]


def test_settings_restart_waits_for_confirmed_shutdown(monkeypatch, tmp_path):
    from src.session_storage import RetentionPlan

    config = AppConfig()
    config.camera.source_type = "synthetic"
    config.camera.width, config.camera.height, config.camera.fps = 320, 180, 60
    root = tk.Tk()
    app = MainWindow(root, config, tmp_path / "config.json")
    app._startup_calibration_opened = True
    launched = []
    after_cancel = []

    def spawn(command, **_kwargs):
        launched.append((command[-2:], app.capture.is_running))

    monkeypatch.setattr("src.main_window.subprocess.Popen", spawn)

    def drive():
        settings = app.open_settings()
        root.after(100, lambda: root.grab_current().destroy())
        app.restart_now(1)
        after_cancel.append(root.grab_current() is settings)
        assert not launched and not app._closing
        monkeypatch.setattr(app, "_show_shutdown_dialog", lambda: RetentionPlan())
        app.restart_now(1)
        assert not launched and app._closing

    root.after(100, drive)
    root.after(6000, root.destroy)
    root.mainloop()
    assert after_cancel == [True]
    assert launched == [(["--startup-camera-index", "1"], False)]


def test_status_strip_aligns_right_and_completes_an_overflow_pass():
    root = tk.Tk()
    root.geometry("340x85")
    metrics = tk.StringVar(value="CAP 120 FPS")
    message = tk.StringVar(value="Ready")
    warning = tk.StringVar()
    strip = StatusStrip(root, LIGHT, metrics, message, warning)
    strip.pack(fill="x")
    try:
        root.update()
        assert strip.itemcget(strip.message_item, "anchor") == "e"
        assert strip.coords(strip.message_item)[0] == strip.winfo_width()
        message.set("A long recording status with a useful detail at the very end. " * 4)
        assert strip.reading_message
        strip._cancel()
        strip._step()
        assert strip._offset > 0
        offset = strip._offset
        metrics.set("CAP 119.9 FPS")
        assert strip._offset == offset
        while strip.reading_message:
            strip._cancel()
            strip._step()
        assert strip._offset == strip._overflow
        strip._cancel()
        strip._step()
        assert strip._offset == 0
        strip.pack_forget()
        root.update_idletasks()
        assert not strip.reading_message and strip._job is None
    finally:
        root.destroy()


def test_export_dialog_selects_multiple_attempts_and_passes_options(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from src.models import AttemptState
    config = AppConfig()
    config.camera.source_type = "synthetic"
    config.shuttle.enabled = False
    config_path = tmp_path / "config.json"
    save_config(config, config_path)
    root = tk.Tk()
    app = MainWindow(root, config, config_path)
    media = tmp_path / "source.mp4"
    media.write_bytes(b"video")
    fake_attempts = [SimpleNamespace(attempt_id=i, temp_video_path=media, state=AttemptState.READY,
                                     roster_label=f"Boys {i}", duration_seconds=10.0) for i in (1, 2)]
    original_attempts = app.attempts.attempts
    monkeypatch.setattr(app.attempts, "attempts", lambda: fake_attempts)
    monkeypatch.setattr("src.main_window.trial_is_active", lambda: False)
    queued = []
    monkeypatch.setattr(app, "_queue_attempt_exports", lambda *args, **kwargs: queued.append(args))
    try:
        app.open_attempt_export_dialog(tail=True)
        dialog = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
        def descendants(widget):
            yield widget
            for child in widget.winfo_children():
                yield from descendants(child)
        widgets = list(descendants(dialog))
        selection = next(w for w in widgets if isinstance(w, tk.Listbox))
        selection.selection_set(0, 1)
        entries = [w for w in widgets if isinstance(w, ttk.Entry)]
        entries[0].delete(0, "end"); entries[0].insert(0, str(tmp_path / "output"))
        entries[1].delete(0, "end"); entries[1].insert(0, "0.5")
        next(w for w in widgets if isinstance(w, ttk.Button) and w.cget("text") == "Export").invoke()
        assert queued == [([1, 2], tmp_path / "output", 30.0, True)]
    finally:
        monkeypatch.setattr(app.attempts, "attempts", original_attempts)
        app.close()
        root.mainloop()
