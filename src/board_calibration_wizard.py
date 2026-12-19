from __future__ import annotations

from dataclasses import replace
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import ttk
from typing import Callable, Sequence

import cv2
import numpy as np
from PIL import Image, ImageTk

from .board_geometry import curved_foul_outline, detect_partial_board
from .i18n import Translator
from .theme import bind_resize_only, configure_popup
from .top_view_projection import (
    ProjectionCalibration,
    camera_legal_normal,
    create_projection_calibration,
    detect_board_corners,
    detect_foul_line,
    foul_line_from_area_px,
    order_board_corners,
)


def foul_band_from_line(line: Sequence[Sequence[float]], frame_size: tuple[int, int], thickness_px: float = 8.0) -> tuple[tuple[float, float], ...]:
    """Return a normalized four-corner band around a two-point foul line."""
    width, height = frame_size
    points = np.asarray(line, dtype=np.float32).reshape(2, 2)
    vector = points[1] - points[0]
    length = max(1e-6, float(np.linalg.norm(vector)))
    normal = np.asarray([-vector[1], vector[0]], np.float32) / length * max(2.0, float(thickness_px)) * .5
    band = np.asarray((points[0] + normal, points[1] + normal, points[1] - normal, points[0] - normal), np.float32)
    band /= np.asarray([width, height], np.float32)
    return tuple((float(x), float(y)) for x, y in band)


def foul_line_from_band(
    points: Sequence[Sequence[float]],
    frame_size: tuple[int, int],
    board_points_px: Sequence[Sequence[float]] = (),
) -> tuple[tuple[float, float], ...]:
    """Resolve the selected foul-strip boundary independently of point order."""
    width, height = frame_size
    band = np.asarray(points, dtype=np.float32).reshape(4, 2)
    band_px = band * np.asarray([width, height], np.float32)
    return foul_line_from_area_px(band_px, board_points_px)


class BoardCalibrationWizard:
    """Startup review of automatically detected board and foul-area geometry."""

    def __init__(
        self,
        master: tk.Misc,
        palette: dict[str, str],
        language: str,
        frame_bgr: np.ndarray,
        roi: Sequence[float],
        camera_signature: str,
        previous: ProjectionCalibration | None,
        previous_foul_area: Sequence[Sequence[float]],
        on_confirm: Callable[[ProjectionCalibration, tuple[tuple[float, float], ...]], None],
        on_close: Callable[[], None],
        current_frame_provider: Callable[[], np.ndarray | None] | None = None,
        source_menu_builder: Callable[[tk.Menu], None] | None = None,
    ) -> None:
        self.master, self.palette = master, palette
        self.t = Translator(language)
        self.frame = frame_bgr.copy()
        self.frame_size = (self.frame.shape[1], self.frame.shape[0])
        self.roi = tuple(float(value) for value in roi)
        self.camera_signature = camera_signature
        self.previous = previous
        self.legal_side_flipped = previous.legal_side_flipped if previous else False
        self._preview_calibration: ProjectionCalibration | None = None
        self.previous_foul_area = tuple(tuple(float(value) for value in point) for point in previous_foul_area)
        self.on_confirm, self.on_close = on_confirm, on_close
        self.current_frame_provider = current_frame_provider
        self.board: list[tuple[float, float]] = []
        self.foul_area: list[tuple[float, float]] = []
        self._previous_board: list[tuple[float, float]] = []
        self._previous_foul_area: list[tuple[float, float]] = []
        self._drag_layer = ""
        self._drag_index: int | None = None
        self._closed = False
        self._detect_generation = 0
        self._detect_queue: Queue[tuple[int, object]] = Queue()
        self._photo: ImageTk.PhotoImage | None = None
        self._photo_key = None
        self._poll_job = None
        self._frame_job = None
        self._bounds = (0.0, 0.0, 1.0, 1.0)

        self.window = tk.Toplevel(master)
        configure_popup(self.window, master)
        self.window.title(self.t("calibration.wizard_title"))
        self.window.transient(master)
        self.window.geometry("1040x720")
        self.window.minsize(680, 500)
        self.window.protocol("WM_DELETE_WINDOW", self.skip)
        self.window.bind("<Escape>", lambda _event: self.skip())
        self.window.bind("<Return>", self._accept_stage)
        self.window.columnconfigure(0, weight=1)
        self.window.rowconfigure(1, weight=1)

        header = ttk.Frame(self.window, style="Panel.TFrame", padding=(16, 13))
        header.grid(row=0, column=0, sticky="ew")
        self.stage_var = tk.StringVar(value=self.t("calibration.stage_points"))
        self.stage_help_var = tk.StringVar(value=self.t("calibration.points_help"))
        ttk.Label(header, textvariable=self.stage_var, style="DialogTitle.TLabel").pack(anchor="w")
        ttk.Label(header, textvariable=self.stage_help_var, style="Muted.TLabel", wraplength=620).pack(anchor="w", pady=(4, 0))

        self.canvas = tk.Canvas(self.window, bg=palette["video"], highlightthickness=1, highlightbackground=palette["border"])
        self.canvas.grid(row=1, column=0, sticky="nsew", padx=16)
        bind_resize_only(self.canvas, lambda _event: self._render())
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", self._release)

        footer = ttk.Frame(self.window, style="Panel.TFrame", padding=(16, 12))
        footer.grid(row=2, column=0, sticky="ew")
        self.status_var = tk.StringVar(value="")
        ttk.Label(footer, textvariable=self.status_var, style="Status.TLabel", wraplength=620).pack(anchor="w")
        self.progress = ttk.Progressbar(footer, mode="indeterminate", length=180, style="Modal.Horizontal.TProgressbar")
        actions = ttk.Frame(footer, style="Panel.TFrame")
        self.actions = actions
        actions.pack(fill="x", pady=(8, 0))
        self.layer = tk.StringVar(value="board")
        self.layer_controls = ttk.Frame(actions, style="Panel.TFrame")
        self.layer_controls.pack(side="left")
        for value, key in (("board", "calibration.board_handles"), ("foul", "calibration.line_handles")):
            ttk.Radiobutton(self.layer_controls, text=self.t(key), value=value, variable=self.layer,
                            command=self._render).pack(side="left", padx=(0, 6))

        if source_menu_builder is not None:
            self.source_button = ttk.Menubutton(actions, text=self.t("calibration.source"))
            self.source_menu = tk.Menu(self.source_button, tearoff=False,
                                       postcommand=lambda: source_menu_builder(self.source_menu))
            self.source_button.configure(menu=self.source_menu)
            self.source_button.pack(side="left", padx=(0, 6))

        self.tools_button = ttk.Menubutton(actions, text=self.t("calibration.tools"))
        self.tools_button.pack(side="left")
        self.tools_menu = tk.Menu(self.tools_button, tearoff=False)
        self.tools_button.configure(menu=self.tools_menu)
        self.tools_menu.add_command(label=self.t("calibration.detect_again"), command=self.detect)
        self.tools_menu.add_command(label=self.t("calibration.use_current_frame"), command=self.use_current_frame,
                                    state="normal" if current_frame_provider else "disabled")
        self.tools_menu.add_command(label=self.t("calibration.reset_previous"), command=self.reset_previous,
                                    state="normal" if previous else "disabled")
        self.btn_cancel = ttk.Button(actions, text=self.t("calibration.cancel"), command=self.skip)
        self.btn_cancel.pack(side="right")
        self.preview_button = ttk.Button(actions, text=self.t("calibration.next_sides"), style="Primary.TButton", command=self.preview)
        self.preview_button.pack(side="right", padx=(0, 6))
        self.back_button = ttk.Button(actions, text=self.t("calibration.back_edit"), command=self.edit)
        self.swap_sides_button = ttk.Button(actions, text=self.t("calibration.swap_sides"), command=self.swap_sides)
        self.confirm_button = ttk.Button(actions, text=self.t("calibration.save"), style="Primary.TButton", command=self.confirm)

        if previous is not None:
            scale = np.asarray(self.frame_size, np.float32)
            self.board = [tuple(map(float, point)) for point in np.asarray(previous.board_corners, np.float32) * scale]
            if len(self.previous_foul_area) == 4:
                self.foul_area = [tuple(map(float, point)) for point in np.asarray(self.previous_foul_area, np.float32) * scale]
            else:
                line = np.asarray(previous.foul_line, np.float32) * scale
                self.foul_area = [tuple(map(float, point)) for point in np.asarray(foul_band_from_line(line, self.frame_size)) * scale]
            self._previous_board = list(self.board)
            self._previous_foul_area = list(self.foul_area)
            self.status_var.set(self.t("calibration.confirm_previous"))
            self._render()
        else:
            self.detect()

        self._poll_job = self.window.after(40, self._poll_detection)
        if self.current_frame_provider is not None:
            self._frame_job = self.window.after(1000, self._refresh_frame)

    def _refresh_frame(self) -> None:
        """Refresh the image without resetting handles or interrupting detection."""
        if self._closed:
            return
        try:
            frame = self.current_frame_provider() if self.current_frame_provider else None
        except Exception:
            frame = None
        if frame is not None and frame.ndim == 3 and frame.size and frame.shape[:2] == self.frame.shape[:2]:
            self.frame = frame.copy()
            self._photo_key = None
            self._render()
        self._frame_job = self.window.after(1000, self._refresh_frame)

    def detect(self) -> None:
        self._detect_generation += 1
        generation = self._detect_generation
        self.progress.pack(anchor="w", before=self.actions)
        self.progress.start(12)
        self.tools_menu.entryconfigure(0, state="disabled")
        self.preview_button.state(["disabled"])
        self.status_var.set(self.t("calibration.detecting"))
        frame, roi = self.frame.copy(), self.roi
        results = self._detect_queue

        def worker() -> None:
            try:
                partial = detect_partial_board(frame, roi)
                if partial is not None:
                    board, band = map(order_board_corners, partial)
                else:
                    board = detect_board_corners(frame, roi, allow_partial=False)
                    line = detect_foul_line(frame, board, allow_partial=False) if board is not None else None
                    band = None if line is None else (
                        np.asarray(foul_band_from_line(line, (frame.shape[1], frame.shape[0])))
                        * (frame.shape[1], frame.shape[0])
                    )
                payload: object = (board, band, partial is not None)
            except (ValueError, cv2.error) as error:
                payload = error
            results.put((generation, payload))

        Thread(target=worker, name="startup-board-calibration", daemon=True).start()

    def _poll_detection(self) -> None:
        if self._closed:
            return
        try:
            while True:
                generation, payload = self._detect_queue.get_nowait()
                if generation != self._detect_generation:
                    continue
                self.progress.stop(); self.progress.pack_forget()
                self.tools_menu.entryconfigure(0, state="normal"); self.preview_button.state(["!disabled"])
                if isinstance(payload, Exception):
                    self._safe_guess()
                    self.status_var.set(self.t("calibration.board_not_found"))
                    self._render()
                    continue
                board, band, partial = payload
                if board is None:
                    self._safe_guess()
                    self.status_var.set(self.t("calibration.board_not_found"))
                else:
                    self.board = [tuple(map(float, point)) for point in board]
                    if band is None:
                        self._guess_foul_band()
                        self.status_var.set(self.t("calibration.foul_not_found"))
                    else:
                        self.foul_area = [tuple(map(float, point)) for point in band]
                        key = "calibration.partial_detected" if partial else "calibration.adjust_points"
                        self.status_var.set(self.t(key))
                self._render()
        except Empty:
            pass
        self._poll_job = self.window.after(40, self._poll_detection)

    def _safe_guess(self) -> None:
        width, height = self.frame_size
        x, y, rw, rh = self.roi
        x0, y0, x1, y1 = x * width, y * height, (x + rw) * width, (y + rh) * height
        self.board = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        self._guess_foul_band()

    def _guess_foul_band(self) -> None:
        if len(self.board) != 4:
            return
        points = np.asarray(self.board, np.float32)
        first = points[0] * .5 + points[3] * .5
        second = points[1] * .5 + points[2] * .5
        normalized = foul_band_from_line((first, second), self.frame_size)
        scale = np.asarray(self.frame_size, np.float32)
        self.foul_area = [tuple(map(float, point)) for point in np.asarray(normalized, np.float32) * scale]

    def reset_previous(self) -> None:
        if self._previous_board and self._previous_foul_area:
            self._detect_generation += 1
            self.progress.stop()
            self.progress.pack_forget()
            self.tools_menu.entryconfigure(0, state="normal")
            self.preview_button.state(["!disabled"])
            self.board = list(self._previous_board)
            self.foul_area = list(self._previous_foul_area)
            self.legal_side_flipped = self.previous.legal_side_flipped if self.previous else False
            self.status_var.set(self.t("calibration.confirm_previous"))
            self._render()

    def use_current_frame(self) -> None:
        """Replace the startup snapshot with the latest live camera frame."""
        if self.current_frame_provider is None:
            return
        try:
            frame = self.current_frame_provider()
        except Exception:
            frame = None
        if frame is None or frame.ndim != 3 or frame.size == 0:
            self.status_var.set(self.t("calibration.current_frame_unavailable"))
            return

        old_width, old_height = self.frame_size
        new_height, new_width = frame.shape[:2]
        old_scale = np.asarray([max(1, old_width), max(1, old_height)], np.float32)
        new_scale = np.asarray([new_width, new_height], np.float32)

        def rescale(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
            if not points:
                return []
            values = np.asarray(points, np.float32) / old_scale * new_scale
            return [tuple(map(float, point)) for point in values]

        # Invalidate any detection still running against the previous frame.
        self._detect_generation += 1
        self.progress.stop(); self.progress.pack_forget()
        self.tools_menu.entryconfigure(0, state="normal"); self.preview_button.state(["!disabled"])
        self.board = rescale(self.board)
        self.foul_area = rescale(self.foul_area)
        self._previous_board = rescale(self._previous_board)
        self._previous_foul_area = rescale(self._previous_foul_area)
        self.frame = frame.copy()
        self.frame_size = (new_width, new_height)
        self.status_var.set(self.t("calibration.current_frame_replaced"))
        self._render()

    def _frame_to_canvas(self, point: Sequence[float]) -> tuple[float, float]:
        left, top, right, bottom = self._bounds
        return left + float(point[0]) / self.frame_size[0] * (right - left), top + float(point[1]) / self.frame_size[1] * (bottom - top)

    def _canvas_to_frame(self, x: float, y: float) -> tuple[float, float] | None:
        left, top, right, bottom = self._bounds
        if not (left <= x <= right and top <= y <= bottom):
            return None
        return ((x - left) / max(1.0, right - left) * self.frame_size[0], (y - top) / max(1.0, bottom - top) * self.frame_size[1])

    def _render(self) -> None:
        if self._closed:
            return
        calibration = self._preview_calibration
        self.canvas.delete("all")
        cw, ch = max(300, self.canvas.winfo_width()), max(220, self.canvas.winfo_height())
        scale = min((cw - 16) / self.frame_size[0], (ch - 16) / self.frame_size[1])
        rw, rh = max(1, int(self.frame_size[0] * scale)), max(1, int(self.frame_size[1] * scale))
        left, top = (cw - rw) / 2, (ch - rh) / 2
        photo_key = (id(self.frame), rw, rh)
        if photo_key != self._photo_key:
            shown = cv2.resize(self.frame, (rw, rh), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
            self._photo = ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(shown, cv2.COLOR_BGR2RGB)))
            self._photo_key = photo_key
        self.canvas.create_image(left, top, image=self._photo, anchor="nw")
        self._bounds = (left, top, left + rw, top + rh)
        boundary = None
        for layer, points, colour in (("board", self.board, "#f5bd4f"), ("foul", self.foul_area, "#ff6675")):
            if len(points) != 4:
                continue
            outline = points
            if calibration is not None and layer == "foul":
                line = np.asarray(calibration.foul_line, np.float32) * self.frame_size
                outline = curved_foul_outline(self.frame, np.asarray(points, np.float32), np.asarray(line, np.float32))
                boundary = outline[:-2] if len(outline) > 4 else line
            coords = [value for point in outline for value in self._frame_to_canvas(point)]
            self.canvas.create_polygon(*coords, outline=colour, fill="", width=1 if calibration else 2)
            if calibration is None and self.layer.get() == layer:
                for index, point in enumerate(points):
                    x, y = self._frame_to_canvas(point)
                    self.canvas.create_oval(x - 6, y - 6, x + 6, y + 6, fill=colour, outline="#111722", width=1)
                    self.canvas.create_text(x + 9, y - 8, text=str(index + 1), fill=colour, anchor="sw")
        if calibration is not None and boundary is not None:
            self._draw_sides(calibration, boundary)

    def _draw_sides(self, calibration: ProjectionCalibration, boundary: np.ndarray) -> None:
        line = np.asarray(calibration.foul_line, np.float32) * self.frame_size
        normal = camera_legal_normal(calibration, self.frame_size)
        midpoint = line.mean(axis=0)
        coords = [value for point in boundary for value in self._frame_to_canvas(point)]
        self.canvas.create_line(*coords, fill="#ffffff", width=2, tags=("judging_line",))
        fractions = (.01, .05, .2, .35, .5, .65, .8, .95, .99)
        samples = np.asarray([(x, y) for x in fractions for y in fractions]) * self.frame_size
        distances = (samples - midpoint) @ normal
        for side, key, colour in (
            (1, "calibration.legal_side", "#35d39a"),
            (-1, "calibration.foul_side", "#ff6675"),
        ):
            target = midpoint + side * normal * min(self.frame_size) * .22
            visible = samples[side * distances > 0]
            if not len(visible):
                continue
            point = min(visible, key=lambda sample: np.linalg.norm(sample - target))
            x, y = self._frame_to_canvas(point)
            label = self.canvas.create_text(x, y, text=self.t(key), fill=colour,
                                            font=("Segoe UI Semibold", 11), tags=(key,))
            x0, y0, x1, y1 = self.canvas.bbox(label)
            backing = self.canvas.create_rectangle(x0 - 5, y0 - 3, x1 + 5, y1 + 3, fill="#111722", outline=colour)
            self.canvas.tag_lower(backing, label)

    def _press(self, event) -> str:
        if self._preview_calibration is not None or self.preview_button.instate(["disabled"]):
            return "break"
        point = self._canvas_to_frame(event.x, event.y)
        if point is None:
            return "break"
        layer = self.layer.get()
        points = self.board if layer == "board" else self.foul_area
        if points:
            distance, index = min((float(np.linalg.norm(np.asarray(existing) - point)), i)
                                  for i, existing in enumerate(points))
            if distance <= max(18.0, self.frame_size[0] * .025):
                self._drag_layer, self._drag_index = layer, index
        return "break"

    def _drag(self, event) -> str:
        if self._drag_index is None:
            return "break"
        point = self._canvas_to_frame(event.x, event.y)
        if point is None:
            return "break"
        points = self.board if self._drag_layer == "board" else self.foul_area
        points[self._drag_index] = point
        self._render()
        return "break"

    def _release(self, _event) -> str:
        self._drag_layer, self._drag_index = "", None
        return "break"

    def _accept_stage(self, _event) -> str:
        if self._preview_calibration is not None:
            self.confirm()
        elif not self.preview_button.instate(["disabled"]):
            self.preview()
        return "break"

    def preview(self) -> None:
        if len(self.board) != 4 or len(self.foul_area) != 4 or self.preview_button.instate(["disabled"]):
            return
        try:
            order_board_corners(self.board)
            order_board_corners(self.foul_area)
            if self.previous and self.previous_foul_area and self.board == self._previous_board and self.foul_area == self._previous_foul_area:
                calibration = self.previous
            else:
                foul_line = foul_line_from_area_px(self.foul_area, self.board)
                calibration = create_projection_calibration(
                    self.board, foul_line, self.frame_size, self.camera_signature, self.previous,
                )
            calibration = replace(calibration, legal_side_flipped=self.legal_side_flipped)
            camera_legal_normal(calibration, self.frame_size)
        except (ValueError, cv2.error):
            self.status_var.set(self.t("calibration.invalid"))
            return
        self._preview_calibration = calibration
        self.layer_controls.pack_forget()
        self.tools_button.pack_forget()
        self.preview_button.pack_forget()
        self.back_button.pack(side="left", padx=(0, 6))
        self.swap_sides_button.pack(side="left")
        self.confirm_button.pack(side="right", padx=(0, 6))
        self.stage_var.set(self.t("calibration.stage_sides"))
        self.stage_help_var.set(self.t("calibration.preview_help"))
        self.status_var.set("")
        self._render()

    def swap_sides(self) -> None:
        if self._preview_calibration is not None:
            self.legal_side_flipped = not self.legal_side_flipped
            self._preview_calibration = replace(self._preview_calibration, legal_side_flipped=self.legal_side_flipped)
            self._render()

    def edit(self) -> None:
        self._preview_calibration = None
        self.back_button.pack_forget()
        self.swap_sides_button.pack_forget()
        self.confirm_button.pack_forget()
        self.layer_controls.pack(side="left")
        self.tools_button.pack(side="left")
        self.preview_button.pack(side="right", padx=(0, 6))
        self.stage_var.set(self.t("calibration.stage_points"))
        self.stage_help_var.set(self.t("calibration.points_help"))
        self.status_var.set("")
        self._render()

    def confirm(self) -> None:
        calibration = self._preview_calibration
        if calibration is None:
            return
        normalized_band = np.asarray(self.foul_area, np.float32) / np.asarray(self.frame_size, np.float32)
        self.on_confirm(calibration, tuple((float(x), float(y)) for x, y in normalized_band))
        self.close()

    def skip(self) -> None:
        self.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._detect_generation += 1
        self.progress.stop()
        if self._frame_job is not None:
            self.window.after_cancel(self._frame_job)
            self._frame_job = None
        if self._poll_job is not None:
            self.window.after_cancel(self._poll_job)
            self._poll_job = None
        try:
            self.window.destroy()
        finally:
            self.on_close()
