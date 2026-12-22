from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import logging
import math
from pathlib import Path
from typing import Any

from .language_catalog import SUPPORTED_LANGUAGES


DEFAULT_HOTKEYS = {
    "freeze_toggle": "space",
    "return_live": "Home",
    "previous_frame": "Left",
    "next_frame": "Right",
    "previous_attempt": "Control-Prior",
    "next_attempt": "Control-Next",
    "previous_athlete": "Alt-Left",
    "next_athlete": "Alt-Right",
    "decision_not_decided": "n",
    "decision_valid": "v",
    "decision_foul": "f",
    "decision_review": "u",
    "mark_passed": "s",
    "add_marker": "m",
    "save_frame": "p",
    "export_attempt": "e",
    "clear_all_recordings": "Control-Delete",
    "toggle_attempts": "a",
    "toggle_competition_board": "b",
    "toggle_timeline": "t",
    "toggle_live_preview": "l",
    "toggle_fullscreen": "F11",
    "reset_view": "r",
    "zoom_in": "plus",
    "zoom_out": "minus",
    "toggle_guide": "g",
    "toggle_comparison": "c",
    "start_competition_wizard": "Control-n",
    "timer_toggle": "",
    "open_top_view": "Return",
}


_LOGGER = logging.getLogger(__name__)

MIN_ATTEMPTS_PANEL_WIDTH = 220
MIN_TIMELINE_HEIGHT = 105
MAX_TIMELINE_HEIGHT = 500


def normalize_guide_angle_deg(value: float) -> float:
    """Normalize a line orientation to the supported, directionless angle range."""
    try:
        angle = float(value)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(angle):
        return 0.0
    # A guide is a line, so orientations 180 degrees apart are equivalent.
    angle = ((angle + 90.0) % 180.0) - 90.0
    return max(-89.9, min(89.9, angle))


@dataclass(slots=True)
class GeneralConfig:
    language: str = "en"
    settings_view: str = "simple"  # simple | advanced
    language_migration_pending: bool = False
    confirm_destructive_actions: bool = True
    show_tooltips: bool = True
    shutdown_retention: dict[str, bool] = field(default_factory=lambda: {"metadata": True, "recordings": True, "exports": True, "frames": True, "diagnostics": False, "temporary": False})
    onboarding_completed: bool = False


@dataclass(slots=True)
class CameraConfig:
    source_type: str = "camera"  # camera | synthetic | file
    device_index: int = 0
    file_path: str = ""
    width: int = 1280
    height: int = 720
    fps: float = 120.0
    fourcc: str = "MJPG"
    backend: str = "DSHOW"  # MF_NATIVE | DSHOW | MSMF | ANY
    buffer_size: int = 1
    loop_file: bool = True
    reconnect_seconds: float = 2.0
    require_4k_120: bool = False


@dataclass(slots=True)
class BufferConfig:
    duration_seconds: float = 30.0
    jpeg_quality: int = 82
    encoder_queue_size: int = 128
    max_memory_mb: int = 4096
    store_every_nth_frame: int = 1


@dataclass(slots=True)
class AttemptsConfig:
    pre_seconds: float = 30.0
    post_seconds: float = 10.0
    retention_minutes: float = 10.0
    max_attempts: int = 24
    max_cache_gb: float = 4.0
    cache_directory: str = "cache"
    recordings_directory: str = "recordings"
    temp_codec: str = "mp4v"
    auto_select_new: bool = True


@dataclass(slots=True)
class AthleteTimerConfig:
    duration_seconds: int = 60
    start_on_return_live: bool = False


@dataclass(slots=True)
class CompetitionConfig:
    competition_name: str = ""
    competition_date: str = ""
    enabled: bool = True
    decision_controls_enabled: bool = True
    require_decision_before_continue: bool = False
    default_decision: str = "Not decided"
    auto_advance_on_attempt_complete: bool = True
    boys_enabled: bool = True
    girls_enabled: bool = True
    boys_competitors: int = 8
    girls_competitors: int = 8
    default_attempts_per_competitor: int = 3
    attempts_overrides: dict[str, int] = field(default_factory=dict)
    active_group: str = "Boys"
    current_competitor_by_group: dict[str, int] = field(default_factory=lambda: {"Boys": 1, "Girls": 1})
    auto_advance_after_decision: bool = False
    auto_save_evidence: bool = True
    prompt_distance_after_valid: bool = False
    prompt_wind_after_valid: bool = False
    auto_return_live: bool = False
    auto_return_delay_seconds: float = 1.5
    show_competitor_selector: bool = True
    show_competition_board: bool = True
    show_state_banner: bool = True
    next_athlete_overlay: bool = False

    # Final round. Qualification ranking is external to this camera tool, so
    # finalists are selected explicitly by the operator.
    final_round_enabled: bool = False
    finalists_count: int = 8
    final_attempts: int = 3
    final_order: str = "reverse"  # same | reverse | manual
    finalist_numbers_by_group: dict[str, list[int]] = field(default_factory=lambda: {"Boys": [], "Girls": []})
    final_round_started_by_group: dict[str, bool] = field(default_factory=lambda: {"Boys": False, "Girls": False})

    # Optional operator aids.
    enable_special_results: bool = False  # Passed / DNS / Withdrawn / Reattempt
    recovery_prompt_enabled: bool = False
    event_export_enabled: bool = False
    keyboard_competition_controls: bool = False
    operator_mode_enabled: bool = False
    camera_diagnostic_enabled: bool = False
    wizard_button_visible: bool = True
    clear_temp_on_new_competition: bool = False


@dataclass(slots=True)
class DisplayConfig:
    refresh_hz: int = 30  # retained for compatibility; performance.preview_refresh_hz is authoritative
    fullscreen: bool = False
    theme: str = "system"  # system | dark | light
    layout: str = "replay_pip"  # replay_pip | side_by_side | replay_only | live_only | comparison | board_detail
    show_attempts_panel: bool = True
    show_announcer_helper: bool = True
    show_timeline: bool = True
    show_status_bar: bool = True
    show_live_preview: bool = True
    show_decision_controls: bool = True
    show_capture_warnings: bool = True
    show_takeoff_assist_badge: bool = True
    attempts_panel_width: int = 360
    timeline_height: int = 105
    guide_enabled: bool = False
    guide_x_ratio: float = 0.5
    guide_y_ratio: float = 0.5
    guide_angle_deg: float = 0.0
    guide_width_px: int = 2
    board_roi_enabled: bool = True
    board_roi_x: float = 0.35
    board_roi_y: float = 0.35
    board_roi_width: float = 0.30
    board_roi_height: float = 0.45
    board_roi_visible: bool = False
    comparison_enabled: bool = True
    comparison_offset_frames: int = 1
    remember_geometry: bool = True
    window_maximized: bool = False
    window_geometry: str = "1360x820"


def clamp_display_panel_sizes(display: DisplayConfig) -> None:
    """Repair transient pane measurements before showing or saving settings."""
    display.attempts_panel_width = max(MIN_ATTEMPTS_PANEL_WIDTH, int(display.attempts_panel_width))
    display.timeline_height = min(
        MAX_TIMELINE_HEIGHT,
        max(MIN_TIMELINE_HEIGHT, int(display.timeline_height)),
    )


@dataclass(slots=True)
class PerformanceConfig:
    preset: str = "balanced"  # quiet | balanced | high | evidence | custom
    preview_refresh_hz: int = 30
    timeline_refresh_hz: int = 30
    status_refresh_hz: int = 4
    attempts_refresh_hz: int = 3
    preview_scale: float = 1.0
    pause_hidden_panels: bool = True
    reduce_when_minimized: bool = True
    adaptive_enabled: bool = False
    menu_throttle_enabled: bool = True


PERFORMANCE_PRESETS: dict[str, dict[str, Any]] = {
    "quiet": {
        "preview_refresh_hz": 20,
        "timeline_refresh_hz": 30,
        "status_refresh_hz": 2,
        "attempts_refresh_hz": 1,
        "preview_scale": 0.65,
        "pause_hidden_panels": True,
        "reduce_when_minimized": True,
        "adaptive_enabled": True,
        "menu_throttle_enabled": True,
        "assist_width": 128,
    },
    "balanced": {
        "preview_refresh_hz": 30,
        "timeline_refresh_hz": 30,
        "status_refresh_hz": 4,
        "attempts_refresh_hz": 3,
        "preview_scale": 1.0,
        "pause_hidden_panels": True,
        "reduce_when_minimized": True,
        "adaptive_enabled": False,
        "menu_throttle_enabled": True,
        "assist_width": 240,
    },
    "high": {
        "preview_refresh_hz": 90,
        "timeline_refresh_hz": 90,
        "status_refresh_hz": 6,
        "attempts_refresh_hz": 4,
        "preview_scale": 1.0,
        "pause_hidden_panels": True,
        "reduce_when_minimized": True,
        "adaptive_enabled": False,
        "menu_throttle_enabled": True,
        "assist_width": 360,
    },
    "evidence": {
        "preview_refresh_hz": 60,
        "timeline_refresh_hz": 60,
        "status_refresh_hz": 4,
        "attempts_refresh_hz": 3,
        "preview_scale": 1.0,
        "pause_hidden_panels": True,
        "reduce_when_minimized": True,
        "adaptive_enabled": False,
        "menu_throttle_enabled": True,
        "assist_width": 480,
    },
}


@dataclass(slots=True)
class TimelineConfig:
    detail_window_seconds: float = 60.0
    min_detail_seconds: float = 1.0
    max_detail_seconds: float = 3600.0
    show_frame_ticks: bool = True
    snap_to_frames: bool = True


@dataclass(slots=True)
class TakeoffAssistConfig:
    enabled: bool = False
    auto_seek_after_freeze: bool = True
    quick_review_enabled: bool = False
    quick_review_speed: float = 0.25
    analysis_seconds_before_freeze: float = 2.5
    analysis_seconds_after_freeze: float = 0.25
    seek_lead_frames: int = 0
    minimum_confidence: float = 0.18
    downscale_width: int = 240
    automatic_monitor_enabled: bool = False
    automatic_verdicts: bool = False
    automatic_post_action: str = "smart"
    automatic_foul_sound: bool = False
    automatic_analysis_timeout_seconds: float = 5.0
    automatic_cooldown_seconds: float = 1.5
    automatic_collect_samples: bool = False


@dataclass(slots=True)
class TopViewProjectionConfig:
    """Persistent geometry for the local take-off-pad projection."""

    enabled: bool = True
    grayscale_when_live: bool = True
    board_corners: list[list[float]] = field(default_factory=list)
    foul_line: list[list[float]] = field(default_factory=list)
    # Four editable corners surrounding the take-off line.  The two-point
    # centreline above remains the projection/measurement compatibility API.
    foul_area: list[list[float]] = field(default_factory=list)
    camera_signature: str = ""
    reference_width: int = 0
    reference_height: int = 0
    pad_length_cm: float = 0.0
    pad_width_cm: float = 0.0
    shoe_width_cm: float = 0.0
    legal_side_flipped: bool = False
    camera_profile: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ExportConfig:
    directory: str = "exports"
    evidence_directory: str = "evidence"
    codec: str = "mp4v"
    target_fps: float = 0.0
    write_sidecar_json: bool = True
    evidence_include_overlay: bool = True
    evidence_save_raw: bool = True


@dataclass(slots=True)
class HotkeyConfig:
    enabled: bool = True
    bindings: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_HOTKEYS))


@dataclass(slots=True)
class ShuttleConfig:
    enabled: bool = True
    direct_hid: bool = True
    vendor_id: int = 0x0B33
    product_ids: list[int] = field(default_factory=lambda: [0x0020, 0x0010, 0x0030])
    poll_timeout_ms: int = 100
    jog_action: str = "step_frame"
    shuttle_action: str = "scrub_frame"
    shuttle_debounce_ms: int = 250
    button_map: dict[str, int] = field(
        default_factory=lambda: {
            "return_live": 1,
            "freeze_toggle": 2,
            "select_latest_capture": 4,
            "hold_playback": 5,
        }
    )
    keyboard_fallback: bool = True


@dataclass(slots=True)
class AppConfig:
    general: GeneralConfig = field(default_factory=GeneralConfig)
    camera: CameraConfig = field(default_factory=CameraConfig)
    buffer: BufferConfig = field(default_factory=BufferConfig)
    attempts: AttemptsConfig = field(default_factory=AttemptsConfig)
    athlete_timer: AthleteTimerConfig = field(default_factory=AthleteTimerConfig)
    competition: CompetitionConfig = field(default_factory=CompetitionConfig)
    display: DisplayConfig = field(default_factory=DisplayConfig)
    performance: PerformanceConfig = field(default_factory=PerformanceConfig)
    timeline: TimelineConfig = field(default_factory=TimelineConfig)
    takeoff_assist: TakeoffAssistConfig = field(default_factory=TakeoffAssistConfig)
    top_view_projection: TopViewProjectionConfig = field(default_factory=TopViewProjectionConfig)
    export: ExportConfig = field(default_factory=ExportConfig)
    hotkeys: HotkeyConfig = field(default_factory=HotkeyConfig)
    shuttle: ShuttleConfig = field(default_factory=ShuttleConfig)

    def validate(self) -> None:
        if self.general.language not in SUPPORTED_LANGUAGES:
            raise ValueError(f"general.language must be one of: {', '.join(SUPPORTED_LANGUAGES)}")
        if self.general.settings_view not in {"simple", "advanced"}:
            raise ValueError("general.settings_view must be simple or advanced")
        if self.camera.source_type not in {"camera", "synthetic", "file"}:
            raise ValueError("camera.source_type must be camera, synthetic, or file")
        if self.camera.backend.upper() not in {"MF_NATIVE", "DSHOW", "MSMF", "ANY"}:
            raise ValueError("camera.backend must be MF_NATIVE, DSHOW, MSMF, or ANY")
        if self.camera.source_type == "file" and not self.camera.file_path.strip():
            raise ValueError("camera.file_path is required for a file source")
        if self.camera.width <= 0 or self.camera.height <= 0:
            raise ValueError("Camera dimensions must be positive")
        if not 1 <= self.camera.fps <= 1000:
            raise ValueError("camera.fps must be between 1 and 1000")
        if len(self.camera.fourcc) != 4:
            raise ValueError("camera.fourcc must contain exactly four characters")
        if not 0 <= self.camera.buffer_size <= 64 or not 0.1 <= self.camera.reconnect_seconds <= 60:
            raise ValueError("Camera buffer/reconnect settings are outside supported limits")
        if not 1 <= self.buffer.duration_seconds <= 600:
            raise ValueError("buffer.duration_seconds must be between 1 and 600")
        if not 1 <= self.buffer.jpeg_quality <= 100:
            raise ValueError("buffer.jpeg_quality must be between 1 and 100")
        if self.buffer.encoder_queue_size < 2:
            raise ValueError("buffer.encoder_queue_size must be at least 2")
        if self.buffer.max_memory_mb < 128:
            raise ValueError("buffer.max_memory_mb must be at least 128")
        if isinstance(self.buffer.store_every_nth_frame, bool) or not isinstance(self.buffer.store_every_nth_frame, int) or not 1 <= self.buffer.store_every_nth_frame <= 100:
            raise ValueError("buffer.store_every_nth_frame must be an integer between 1 and 100")
        if self.attempts.pre_seconds < 0 or self.attempts.post_seconds < 0:
            raise ValueError("Attempt pre/post roll cannot be negative")
        if self.attempts.retention_minutes < 0.5:
            raise ValueError("Attempt retention must be at least 0.5 minutes")
        if not 1 <= self.attempts.max_attempts <= 500:
            raise ValueError("attempts.max_attempts must be between 1 and 500")
        if self.attempts.max_cache_gb < 0.1:
            raise ValueError("attempts.max_cache_gb must be at least 0.1")
        if isinstance(self.athlete_timer.duration_seconds, bool) or not isinstance(self.athlete_timer.duration_seconds, int) or not 1 <= self.athlete_timer.duration_seconds <= 600:
            raise ValueError("athlete_timer.duration_seconds must be an integer between 1 and 600")
        if len(self.attempts.temp_codec) != 4 or len(self.export.codec) != 4:
            raise ValueError("Video codecs must contain exactly four characters")
        c = self.competition
        if not 0 <= c.boys_competitors <= 200 or not 0 <= c.girls_competitors <= 200:
            raise ValueError("Competitor counts must be between 0 and 200")
        if not 1 <= c.default_attempts_per_competitor <= 20:
            raise ValueError("Attempts per competitor must be between 1 and 20")
        if not 1 <= c.final_attempts <= 20:
            raise ValueError("Final attempts must be between 1 and 20")
        if not 1 <= c.finalists_count <= 200:
            raise ValueError("Finalists count must be between 1 and 200")
        if c.final_order not in {"same", "reverse", "manual"}:
            raise ValueError("Unsupported final order")
        if c.active_group not in {"Boys", "Girls"}:
            raise ValueError("competition.active_group must be Boys or Girls")
        if not 0 <= c.auto_return_delay_seconds <= 30:
            raise ValueError("Auto-return delay must be between 0 and 30 seconds")
        if not isinstance(c.prompt_distance_after_valid, bool) or not isinstance(c.prompt_wind_after_valid, bool):
            raise ValueError("Distance and wind prompts must be true or false")
        for key, value in c.attempts_overrides.items():
            if ":" not in str(key) or not 1 <= int(value) <= 20:
                raise ValueError("Invalid per-athlete attempts override")
        for group, values in c.finalist_numbers_by_group.items():
            if group not in {"Boys", "Girls"} or any(int(v) < 1 for v in values):
                raise ValueError("Invalid finalist list")
        if self.display.theme not in {"system", "dark", "light"}:
            raise ValueError("display.theme must be system, dark, or light")
        if self.display.layout not in {"replay_pip", "side_by_side", "replay_only", "live_only", "comparison", "board_detail"}:
            raise ValueError("Unsupported display.layout")
        if not 5 <= self.display.refresh_hz <= 240:
            raise ValueError("display.refresh_hz must be between 5 and 240")
        p = self.performance
        if p.preset not in {"quiet", "balanced", "high", "evidence", "custom"}:
            raise ValueError("Unsupported performance preset")
        if not 5 <= p.preview_refresh_hz <= 240 or not 5 <= p.timeline_refresh_hz <= 120:
            raise ValueError("Performance refresh rates are outside supported limits")
        if not 1 <= p.status_refresh_hz <= 30 or not 1 <= p.attempts_refresh_hz <= 30:
            raise ValueError("Status refresh rates are outside supported limits")
        if not 0.25 <= p.preview_scale <= 1.0:
            raise ValueError("Preview scale must be between 0.25 and 1.0")
        if not 0 <= self.display.guide_x_ratio <= 1 or not 0 <= self.display.guide_y_ratio <= 1:
            raise ValueError("Guide position must be within the image")
        if not -89.9 <= self.display.guide_angle_deg <= 89.9:
            raise ValueError("Guide angle must be between -89.9 and 89.9 degrees")
        if not 1 <= self.display.guide_width_px <= 20:
            raise ValueError("display.guide_width_px must be between 1 and 20")
        if not 1 <= self.display.comparison_offset_frames <= 100:
            raise ValueError("display.comparison_offset_frames must be between 1 and 100")
        if self.display.attempts_panel_width < MIN_ATTEMPTS_PANEL_WIDTH or not MIN_TIMELINE_HEIGHT <= self.display.timeline_height <= MAX_TIMELINE_HEIGHT:
            raise ValueError("Display panel sizes are outside supported limits")
        if not isinstance(self.display.window_maximized, bool):
            raise ValueError("display.window_maximized must be true or false")
        for value in (self.display.board_roi_x, self.display.board_roi_y, self.display.board_roi_width, self.display.board_roi_height):
            if not 0 <= value <= 1:
                raise ValueError("Board ROI values must be between 0 and 1")
        if self.display.board_roi_width <= 0 or self.display.board_roi_height <= 0:
            raise ValueError("Board ROI must have a positive size")
        if self.display.board_roi_x + self.display.board_roi_width > 1.0001 or self.display.board_roi_y + self.display.board_roi_height > 1.0001:
            raise ValueError("Board ROI must fit inside the image")
        if self.timeline.min_detail_seconds != 1.0 or self.timeline.max_detail_seconds != 3600.0:
            raise ValueError("timeline zoom range must be exactly 1 to 3600 seconds")
        if not self.timeline.min_detail_seconds <= self.timeline.detail_window_seconds <= self.timeline.max_detail_seconds:
            raise ValueError("timeline detail window must stay inside the zoom range")
        a = self.takeoff_assist
        if a.analysis_seconds_before_freeze <= 0 or a.analysis_seconds_after_freeze < 0:
            raise ValueError("Take-off analysis window is invalid")
        if not 0 <= a.minimum_confidence <= 1:
            raise ValueError("Take-off confidence must be between 0 and 1")
        if not 80 <= a.downscale_width <= 1280:
            raise ValueError("Take-off analysis width must be between 80 and 1280")
        if not 0.01 <= a.quick_review_speed <= 4.0:
            raise ValueError("takeoff_assist.quick_review_speed must be between 0.01 and 4")
        if not -1000 <= a.seek_lead_frames <= 1000:
            raise ValueError("takeoff_assist.seek_lead_frames must be between -1000 and 1000")
        if a.automatic_post_action not in {"smart", "freeze", "live"}:
            raise ValueError("takeoff_assist.automatic_post_action must be smart, freeze or live")
        if not 1.0 <= a.automatic_analysis_timeout_seconds <= 15.0:
            raise ValueError("takeoff_assist.automatic_analysis_timeout_seconds must be between 1 and 15")
        if not .5 <= a.automatic_cooldown_seconds <= 10.0:
            raise ValueError("takeoff_assist.automatic_cooldown_seconds must be between 0.5 and 10")
        projection = self.top_view_projection
        if not isinstance(projection.enabled, bool):
            raise ValueError("top_view_projection.enabled must be true or false")
        for name, points, expected in (
            ("board_corners", projection.board_corners, 4),
            ("foul_line", projection.foul_line, 2),
            ("foul_area", projection.foul_area, 4),
        ):
            if points and len(points) != expected:
                raise ValueError(f"top_view_projection.{name} must contain {expected} points")
            for point in points:
                if not isinstance(point, (list, tuple)) or len(point) != 2:
                    raise ValueError(f"top_view_projection.{name} points must contain x and y")
                if any(not isinstance(value, (int, float)) or not 0 <= float(value) <= 1 for value in point):
                    raise ValueError(f"top_view_projection.{name} coordinates must be between 0 and 1")
        if not isinstance(projection.camera_signature, str):
            raise ValueError("top_view_projection.camera_signature must be text")
        if not isinstance(projection.legal_side_flipped, bool):
            raise ValueError("top_view_projection.legal_side_flipped must be true or false")
        if not isinstance(projection.camera_profile, dict):
            raise ValueError("top_view_projection.camera_profile must be an object")
        if projection.reference_width < 0 or projection.reference_height < 0:
            raise ValueError("top_view_projection reference dimensions cannot be negative")
        for name in ("pad_length_cm", "pad_width_cm", "shoe_width_cm"):
            value = float(getattr(projection, name))
            if value < 0 or value > 1000:
                raise ValueError(f"top_view_projection.{name} must be between 0 and 1000")
        if not 0 <= self.export.target_fps <= 1000:
            raise ValueError("export.target_fps must be between 0 and 1000")
        if not isinstance(self.hotkeys.bindings, dict):
            raise ValueError("hotkeys.bindings must be an object")
        if not isinstance(self.general.onboarding_completed, bool):
            raise ValueError("general.onboarding_completed must be true or false")
        assigned: dict[str, str] = {}
        for action, binding in self.hotkeys.bindings.items():
            if not isinstance(action, str) or not isinstance(binding, str):
                raise ValueError("Hotkey action names and bindings must be strings")
            normalized = binding.strip().lower()
            if not normalized:
                continue
            if normalized in assigned:
                raise ValueError(f"Hotkey {binding} is assigned to both {assigned[normalized]} and {action}")
            assigned[normalized] = action
        s = self.shuttle
        if not 1 <= s.poll_timeout_ms <= 5000 or not 0 <= s.shuttle_debounce_ms <= 5000:
            raise ValueError("Shuttle timing settings are outside supported limits")
        if not 0 <= s.vendor_id <= 0xFFFF or any(not 0 <= int(value) <= 0xFFFF for value in s.product_ids):
            raise ValueError("Shuttle USB identifiers must be 16-bit values")


def apply_performance_preset(config: AppConfig, preset: str) -> None:
    if preset not in PERFORMANCE_PRESETS:
        if preset != "custom":
            raise ValueError(f"Unknown performance preset: {preset}")
        config.performance.preset = "custom"
        return
    values = PERFORMANCE_PRESETS[preset]
    p = config.performance
    p.preset = preset
    for key in ("preview_refresh_hz", "timeline_refresh_hz", "status_refresh_hz", "attempts_refresh_hz", "preview_scale", "pause_hidden_panels", "reduce_when_minimized", "adaptive_enabled", "menu_throttle_enabled"):
        setattr(p, key, values[key])
    config.display.refresh_hz = p.preview_refresh_hz
    # Performance presets reduce presentation/analysis workload. They do not
    # silently change the quality of frames retained as evidence. Buffer JPEG
    # quality remains an explicit Advanced/Performance choice.
    config.takeoff_assist.downscale_width = int(values["assist_width"])


def apply_low_resource_mode(config: AppConfig) -> None:
    """Apply an explicit older-PC profile while keeping camera capture at its requested FPS.

    Unlike the presentation-only presets, this mode deliberately stores every
    second captured frame. A 120 FPS camera therefore produces a 60 FPS replay.
    It is only applied through an explicit operator action or CLI flag.
    """
    apply_performance_preset(config, "quiet")
    config.buffer.duration_seconds = min(config.buffer.duration_seconds, 15.0)
    config.buffer.jpeg_quality = min(config.buffer.jpeg_quality, 72)
    config.buffer.encoder_queue_size = min(config.buffer.encoder_queue_size, 64)
    config.buffer.max_memory_mb = min(config.buffer.max_memory_mb, 1024)
    config.buffer.store_every_nth_frame = max(config.buffer.store_every_nth_frame, 2)


def _deep_update(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_update(base[key], value)
        else:
            base[key] = value
    return base


def config_from_dict(data: dict[str, Any]) -> AppConfig:
    if not isinstance(data, dict):
        raise ValueError("The root of config.json must be a JSON object")
    # Capture Mode was removed after 6.2.7.  Its old object is deliberately
    # ignored so an existing config upgrades to the buffer workflow without
    # being quarantined as malformed.
    data = dict(data)
    had_settings_view = isinstance(data.get("general"), dict) and "settings_view" in data["general"]
    data.pop("capture", None)
    if isinstance(data.get("general"), dict):
        general = dict(data["general"])
        general.pop("recording_mode_prompted", None)
        # The startup Details disclosure was removed; discard its old
        # preference while preserving the rest of an existing config.
        general.pop("progress_details_expanded", None)
        data["general"] = general
    if isinstance(data.get("camera"), dict) and isinstance(data["camera"].get("backend"), str):
        camera = dict(data["camera"])
        camera["backend"] = camera["backend"].upper()
        data["camera"] = camera
    merged = _deep_update(asdict(AppConfig()), data)
    try:
        config = AppConfig(
            general=GeneralConfig(**merged["general"]),
            camera=CameraConfig(**merged["camera"]),
            buffer=BufferConfig(**merged["buffer"]),
            attempts=AttemptsConfig(**merged["attempts"]),
            athlete_timer=AthleteTimerConfig(**merged["athlete_timer"]),
            competition=CompetitionConfig(**merged["competition"]),
            display=DisplayConfig(**merged["display"]),
            performance=PerformanceConfig(**merged["performance"]),
            timeline=TimelineConfig(**merged["timeline"]),
            takeoff_assist=TakeoffAssistConfig(**merged["takeoff_assist"]),
            top_view_projection=TopViewProjectionConfig(**merged["top_view_projection"]),
            export=ExportConfig(**merged["export"]),
            hotkeys=HotkeyConfig(**merged["hotkeys"]),
            shuttle=ShuttleConfig(**merged["shuttle"]),
        )
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Invalid configuration structure: {exc}") from exc
    if not had_settings_view:
        # Existing installations retain the complete Settings surface.  New
        # configurations are created directly from AppConfig and use Simple.
        config.general.settings_view = "advanced"
    # Migrate pre-2.3 configs which only had display.refresh_hz.
    if "performance" not in data:
        config.performance.preview_refresh_hz = config.display.refresh_hz
    # Timeline zoom supports precise one-second review through a one-hour
    # overview. Normalize older saved ranges without quarantining the config.
    config.timeline.min_detail_seconds = 1.0
    config.timeline.max_detail_seconds = 3600.0
    config.timeline.detail_window_seconds = max(
        config.timeline.min_detail_seconds,
        min(config.timeline.max_detail_seconds, float(config.timeline.detail_window_seconds)),
    )
    config.hotkeys.bindings = {**DEFAULT_HOTKEYS, **config.hotkeys.bindings}
    config.takeoff_assist.automatic_verdicts = False
    config.takeoff_assist.automatic_foul_sound = False
    config.shuttle.shuttle_action = "scrub_frame"
    # Repair angles written by older calibration paths before strict validation.
    config.display.guide_angle_deg = normalize_guide_angle_deg(config.display.guide_angle_deg)
    config.validate()
    return config


def load_config(path: str | Path) -> AppConfig:
    path = Path(path)
    if not path.exists():
        config = referee_default_config()
        save_config(config, path)
        return config
    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        return config_from_dict(data)
    except (json.JSONDecodeError, TypeError, ValueError, KeyError, OverflowError) as exc:
        backup = _quarantine_invalid_config(path)
        _LOGGER.warning(
            "Invalid configuration recovered: path=%s backup=%s error=%s",
            path,
            backup or "unavailable",
            exc,
        )
        config = referee_default_config()
        save_config(config, path)
        return config


def referee_default_config() -> AppConfig:
    """New installations open an independent video review workspace."""
    config = AppConfig()
    config.competition.enabled = False
    config.competition.show_competition_board = False
    config.display.show_attempts_panel = False
    config.display.layout = "replay_only"
    config.display.show_live_preview = False
    config.timeline.detail_window_seconds = 3.0
    config.shuttle.shuttle_action = "scrub_frame"
    return config


def _quarantine_invalid_config(path: Path) -> Path | None:
    """Move a malformed config aside without overwriting an earlier backup."""
    for index in range(100):
        suffix = ".corrupt" if index == 0 else f".corrupt.{index}"
        backup = path.with_name(path.name + suffix)
        if backup.exists():
            continue
        try:
            path.replace(backup)
        except OSError:
            return None
        return backup
    return None


def save_config(config: AppConfig, path: str | Path) -> None:
    # Calibration can legitimately produce a horizontal line (90 degrees).
    # Persist its normalized equivalent instead of blocking unrelated actions.
    config.display.guide_angle_deg = normalize_guide_angle_deg(config.display.guide_angle_deg)
    config.validate()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8") as file:
        json.dump(asdict(config), file, ensure_ascii=False, indent=2)
        file.write("\n")
    temp.replace(path)
