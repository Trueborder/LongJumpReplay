import tkinter as tk
from tkinter import ttk
import math
import time
from threading import Event

import pytest

from src import __version__
from src.config import AppConfig
from src.camera_devices import CameraDevice
from src.settings_dialog import SettingsDialog
from src.theme import COMPACT_UI_RATIO, ThemeManager


def _wait_for(root, condition):
    deadline = time.monotonic() + 2
    while not condition() and time.monotonic() < deadline:
        root.update()
        time.sleep(.005)
    assert condition()


def test_category_settings_dialog_builds_all_pages(monkeypatch):
    monkeypatch.setattr(
        "src.settings_dialog.enumerate_camera_devices",
        lambda current: [CameraDevice(0, "Lenovo Built-in"), CameraDevice(1, "OBS Virtual Camera")],
    )
    root = tk.Tk(); root.withdraw()
    native_scaling = float(root.tk.call("tk", "scaling"))
    theme_manager = ThemeManager(root); theme_manager.apply("dark"); applied = []
    dialog = SettingsDialog(root, AppConfig(), applied.append)
    dialog.update_idletasks()
    style = ttk.Style(dialog)
    assert "Checkbutton.indicator" in str(style.layout("TCheckbutton"))
    assert "Button.border" in str(style.layout("TButton"))
    assert "Combobox.downarrow" in str(style.layout("TCombobox"))
    assert math.isclose(theme_manager.tk_scaling, max(1.0, native_scaling * COMPACT_UI_RATIO), rel_tol=.01)
    assert math.isclose(float(root.tk.call("tk", "scaling")), theme_manager.tk_scaling, rel_tol=.01)
    assert "camera_device_choice" not in dialog._vars
    assert dialog.roster_tree is None
    assert dialog.notebook.select() == str(dialog._pages["general"])
    assert dialog.notebook.tab(dialog._pages["advanced"], "state") == "hidden"
    first_checkbox = next(widget for _card, widget, _desc in dialog._setting_rows if isinstance(widget, ttk.Checkbutton))
    assert first_checkbox.instate(["selected"])
    first_checkbox.invoke(); dialog.update_idletasks()
    assert first_checkbox.instate(["!selected"])
    theme_manager.apply("light")
    assert math.isclose(float(root.tk.call("tk", "scaling")), theme_manager.tk_scaling, rel_tol=.01)
    assert "Checkbutton.indicator" in str(style.layout("TCheckbutton"))
    assert set(dialog._pages) == {
        "general", "camera_recording", "competition", "judging",
        "board_assist", "workspace_controls", "licence", "advanced",
    }
    # Opening Advanced first must not build the Camera tab.
    dialog._set_settings_view("advanced")
    dialog.notebook.select(dialog._pages["advanced"])
    root.update()
    assert dialog._vars["fourcc"].get() == AppConfig().camera.fourcc
    assert "camera_device_choice" not in dialog._vars
    dialog.notebook.select(dialog._pages["camera_recording"])
    root.update()
    assert str(dialog.camera_device_combo.cget("state")) == "readonly"
    assert str(dialog.camera_file_entry.cget("state")) == "disabled"
    assert dialog.camera_file_browse_button.instate(["disabled"])
    source_combos = [widget for _card, widget, _desc in dialog._setting_rows if isinstance(widget, ttk.Combobox) and "camera" in tuple(widget.cget("values"))]
    assert source_combos and "synthetic" not in tuple(source_combos[0].cget("values"))
    _wait_for(root, lambda: tuple(dialog.camera_device_combo.cget("values")) ==
              ("0 · Lenovo Built-in", "1 · OBS Virtual Camera"))
    dialog._vars["camera_device_choice"].set("1 · OBS Virtual Camera")
    assert dialog._vars["device"].get() == 1
    dialog._choose_performance_preset("quiet")
    assert dialog._vars["preview_hz"].get() == 20
    assert dialog._vars["store_nth"].get() == 1
    assert dialog._vars["buffer_memory"].get() == AppConfig().buffer.max_memory_mb
    general_rows = [
        (entry["card"], entry["widget"], next(desc for card, _widget, desc in dialog._setting_rows if card is entry["card"]))
        for entry in dialog._search_entries if entry["page"] == "general"
    ]
    dialog._show_page("general"); dialog.update_idletasks()
    assert len({widget.winfo_x() for _card, widget, _desc in general_rows}) == 1
    described = [desc for _card, _widget, desc in general_rows if desc is not None]
    assert len(described) == len(general_rows)
    assert len({desc.winfo_x() for desc in described}) == 1
    dialog._vars["show_tooltips"].set(False); dialog.update_idletasks()
    assert all(not desc.winfo_manager() for desc in described)
    dialog._vars["show_tooltips"].set(True); dialog.update_idletasks()
    assert all(desc.winfo_manager() == "grid" for desc in described)
    dialog._show_page("competition")
    assert dialog._current_page == "competition"
    assert dialog.roster_tree is not None
    assert dialog._vars["athlete_timer_duration"].get() == 60
    for page in dialog._pages:
        dialog._show_page(page); dialog.update_idletasks()
        assert dialog.apply_button.winfo_manager() == "pack"
        assert dialog.apply_close_button.winfo_manager() == "pack"
        assert dialog.footer.winfo_manager() == "grid"
        assert dialog.notebook.select() == str(dialog._pages[page])
    assert not dialog._vars["automatic_verdicts"].get()
    assert not dialog._vars["timer_start_on_return_live"].get()
    assert dialog._vars["projection_grayscale_live"].get()
    dialog._vars["automatic_verdicts"].set(True)
    dialog._vars["timer_start_on_return_live"].set(True)
    dialog._vars["projection_grayscale_live"].set(False)
    updated = dialog._apply_vars()
    assert updated.takeoff_assist.automatic_verdicts
    assert updated.athlete_timer.start_on_return_live
    assert not updated.top_view_projection.grayscale_when_live
    assert dialog.hotkey_tree.set("timer_toggle", "key") == ""
    dialog._set_settings_view("simple")
    dialog._dirty = False
    dialog.search_var.set("FOURCC"); dialog.update_idletasks()
    assert not dialog._dirty
    assert dialog.search_results.winfo_manager() == "pack"
    assert len(dialog.search_results_tree.get_children()) == 1
    dialog._open_selected_search_result(); dialog.update_idletasks()
    assert dialog._current_page == "advanced"
    assert dialog.search_var.get() == ""
    dialog.search_var.set("version"); dialog.update_idletasks()
    assert any(dialog.search_results_tree.set(item, "setting") == "Application version" for item in dialog.search_results_tree.get_children())
    dialog._open_selected_search_result(); dialog.update_idletasks()
    assert dialog._current_page == "licence"
    assert dialog.notebook.tab(dialog._pages["advanced"], "state") == "hidden"
    assert not dialog._dirty
    dialog.destroy(); root.destroy()


def test_camera_file_source_can_be_typed_or_chosen(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "src.settings_dialog.enumerate_camera_devices",
        lambda current: [CameraDevice(current, "Current camera")],
    )
    chosen = tmp_path / "jump replay.mp4"
    monkeypatch.setattr("src.settings_dialog.filedialog.askopenfilename", lambda **_kwargs: str(chosen))
    root = tk.Tk(); root.geometry("2x2+0+0"); ThemeManager(root).apply("dark")
    config = AppConfig(); config.general.language = "cs"
    dialog = SettingsDialog(root, config, lambda _updated: None)
    dialog.geometry("720x460"); dialog._show_page("camera_recording"); dialog.update()
    assert dialog.camera_file_browse_button.winfo_rootx() + dialog.camera_file_browse_button.winfo_width() <= dialog.page_host.winfo_rootx() + dialog.page_host.winfo_width()

    dialog._vars["source"].set("file")
    assert str(dialog.camera_device_combo.cget("state")) == "disabled"
    assert str(dialog.camera_file_entry.cget("state")) == "normal"
    assert dialog.camera_file_browse_button.instate(["!disabled"])
    assert dialog.camera_width_entry.instate(["disabled"])
    assert dialog.camera_height_entry.instate(["disabled"])
    assert dialog.camera_fps_entry.instate(["disabled"])

    dialog.camera_file_browse_button.invoke()
    assert dialog._vars["file_path"].get() == str(chosen)
    updated = dialog._apply_vars()
    assert updated.camera.source_type == "file"
    assert updated.camera.file_path == str(chosen)

    dialog.destroy(); root.destroy()


def test_settings_repairs_invalid_runtime_panel_measurements(monkeypatch):
    monkeypatch.setattr(
        "src.settings_dialog.enumerate_camera_devices",
        lambda current: [CameraDevice(current, "Current camera")],
    )
    config = AppConfig()
    config.display.attempts_panel_width = 1
    config.display.timeline_height = 900
    root = tk.Tk(); root.withdraw(); ThemeManager(root).apply("dark")
    dialog = SettingsDialog(root, config, lambda _updated: None)

    assert "attempts_width" not in dialog._vars
    assert "timeline_height" not in dialog._vars
    dialog._apply_vars().validate()

    dialog.destroy(); root.destroy()


def test_saving_general_settings_preserves_camera_and_recording_quality(monkeypatch):
    monkeypatch.setattr("src.settings_dialog.enumerate_camera_devices", lambda _current: [])
    config = AppConfig()
    config.camera.source_type = "synthetic"
    config.camera.width, config.camera.height, config.camera.fps = 1280, 720, 120
    config.buffer.jpeg_quality = 94
    config.buffer.store_every_nth_frame = 1
    root = tk.Tk(); root.withdraw()
    dialog = SettingsDialog(root, config, lambda _updated: None)
    try:
        dialog._set_settings_view("advanced")
        updated = dialog._apply_vars()
        assert updated.general.settings_view == "advanced"
        assert updated.camera == config.camera
        assert updated.buffer == config.buffer
        assert updated.attempts.temp_codec == config.attempts.temp_codec
        assert updated.export == config.export
        assert set(dialog._page_builders) == set(dialog._pages) - {"general"}
    finally:
        dialog.destroy()
        root.destroy()


def test_settings_can_start_manual_update_check(monkeypatch):
    monkeypatch.setattr(
        "src.settings_dialog.enumerate_camera_devices",
        lambda current: [CameraDevice(current, "Current camera")],
    )
    root = tk.Tk(); root.withdraw(); ThemeManager(root).apply("dark")
    requested_from = []
    dialog = SettingsDialog(
        root,
        AppConfig(),
        lambda _updated: None,
        on_check_updates=requested_from.append,
    )

    dialog._show_page("licence")
    assert dialog.check_updates_button.cget("text") == "Check for updates…"
    assert dialog.check_updates_button.instate(["!disabled"])
    dialog.check_updates_button.invoke()
    assert requested_from == [dialog]

    dialog.destroy(); root.destroy()


def test_licence_page_shows_diagnostics_and_copies_safe_summary(monkeypatch):
    monkeypatch.setattr(
        "src.settings_dialog.enumerate_camera_devices",
        lambda current: [CameraDevice(current, "Current camera")],
    )
    monkeypatch.setattr(
        "src.activation.authorization_details",
        lambda: (True, "authorization.accepted", {
            "license_type": "lifetime", "expires_at": 1_900_000_000,
            "max_devices": 2, "machine_id": "must-not-be-copied",
        }, 1_800_000_000),
    )
    monkeypatch.setattr(
        "src.trial.trial_status",
        lambda: __import__("src.trial", fromlist=["TrialStatus"]).TrialStatus(True, False, 1, 2, 1_900_000_000),
    )
    monkeypatch.setattr("src.settings_dialog.show_themed_info", lambda *args: None)
    root = tk.Tk(); root.withdraw(); ThemeManager(root).apply("dark")
    dialog = SettingsDialog(root, AppConfig(), lambda _updated: None)
    dialog._show_page("licence")
    dialog._copy_support_summary()
    summary = dialog.clipboard_get()
    assert __version__ in summary
    assert "lifetime" in summary
    assert "must-not-be-copied" not in summary
    assert "machine_id" not in summary
    assert dialog.copy_support_button.instate(["!disabled"])
    dialog.destroy(); root.destroy()



def test_settings_judging_is_independent_and_footer_does_not_shift(monkeypatch):
    def unexpected_scan(_index):
        raise AssertionError("Opening Judging should not scan cameras")

    monkeypatch.setattr("src.settings_dialog.enumerate_camera_devices", unexpected_scan)
    root = tk.Tk()
    dialog = SettingsDialog(root, AppConfig(), lambda _: None)
    try:
        dialog.geometry("720x460")
        dialog._show_page("judging")
        root.update()
        baseline = (dialog.restore_button.winfo_x(), dialog.apply_button.winfo_x())
        dialog._vars["evidence_raw"].set(False)
        root.update_idletasks()
        assert baseline == (dialog.restore_button.winfo_x(), dialog.apply_button.winfo_x())
        assert not dialog._apply_vars().export.evidence_save_raw
        assert "camera_recording" in dialog._page_builders
    finally:
        dialog.destroy()
        root.destroy()


def test_settings_camera_probe_leaves_tabs_and_search_responsive(monkeypatch):
    scanning, release = Event(), Event()

    def camera_list(_index):
        scanning.set()
        release.wait(2)
        return [CameraDevice(0, "Test camera")]

    monkeypatch.setattr("src.settings_dialog.enumerate_camera_devices", camera_list)
    root = tk.Tk()
    dialog = SettingsDialog(root, AppConfig(), lambda _: None)
    try:
        dialog._show_page("camera_recording")
        assert scanning.wait(.5)
        dialog._show_page("judging")
        dialog.search_var.set("FOURCC")
        _wait_for(root, lambda: bool(dialog._search_result_rows))
        assert not release.is_set()
        assert len(dialog._search_result_rows) == 1
        dialog._open_selected_search_result()
        assert dialog._current_page == "advanced"
        release.set()
        _wait_for(root, lambda: dialog._vars["camera_device_choice"].get() == "0 · Test camera")
        assert not dialog._dirty
    finally:
        release.set()
        dialog.destroy()
        root.destroy()



def test_settings_roster_refreshes_from_inputs_and_preserves_selection():
    root = tk.Tk()
    dialog = SettingsDialog(root, AppConfig(), lambda _: None)
    try:
        dialog._show_page("competition")
        root.update()
        tree = dialog.roster_tree
        tree.selection_set("Boys:3")
        dialog._vars["boys_count"].set(12)
        dialog._vars["girls_enabled"].set(False)
        dialog._vars["default_tries"].set(5)
        root.update_idletasks()
        assert len(tree.get_children()) == 12
        assert tree.selection() == ("Boys:3",)
        assert tree.set("Boys:12", "tries") == "5"
        dialog.override_var.set(4)
        dialog._apply_roster_override()
        assert dialog._apply_vars().competition.attempts_overrides["Boys:3"] == 4
        dialog._clear_roster_override()
        assert "Boys:3" not in dialog._apply_vars().competition.attempts_overrides
    finally:
        dialog.destroy()
        root.destroy()


def test_settings_performance_preset_preserves_pending_evidence_quality():
    root = tk.Tk()
    dialog = SettingsDialog(root, AppConfig(), lambda _: None)
    try:
        dialog._show_page("advanced")
        dialog._vars["jpeg_quality"].set(94)
        dialog._choose_performance_preset("quiet")
        updated = dialog._apply_vars()
        assert updated.buffer.jpeg_quality == 94
        assert updated.buffer.store_every_nth_frame == 1
        assert updated.performance.preview_refresh_hz == 20
        assert "board_assist" in dialog._page_builders
    finally:
        dialog.destroy()
        root.destroy()



def test_settings_shuttle_button_mapping_rejects_duplicate_actions():
    root = tk.Tk()
    dialog = SettingsDialog(root, AppConfig(), lambda _: None)
    try:
        dialog._show_page("workspace_controls")
        dialog.shuttle_vars[1].set("hold_playback")
        dialog.shuttle_vars[2].set("hold_playback")
        with pytest.raises(ValueError, match="only one button"):
            dialog._apply_vars()
        dialog.shuttle_vars[2].set("none")
        dialog.shuttle_vars[5].set("none")
        assert dialog._apply_vars().shuttle.button_map["hold_playback"] == 1
    finally:
        dialog.destroy()
        root.destroy()
