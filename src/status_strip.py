from __future__ import annotations

import math
import tkinter as tk
from tkinter import font as tkfont

from .theme import FONT_METADATA, bind_resize_only


class StatusStrip(tk.Canvas):
    """Keep live metrics and the latest operator message on a single line."""

    def __init__(self, parent, palette, metrics, message, warning):
        self.font = tkfont.Font(parent, font=FONT_METADATA)
        super().__init__(parent, height=self.font.metrics("linespace") + 4, width=1,
                         highlightthickness=0, borderwidth=0, takefocus=False)
        self.variables = metrics, message, warning
        self.metrics_item = self.create_text(0, 0, anchor="w", font=self.font)
        self.message_item = self.create_text(0, 0, anchor="w", font=self.font)
        self._mask = self.create_rectangle(0, 0, 0, 0, outline="")
        self._job = None
        self._offset = 0
        self._signature = None
        self._overflow = 0
        self._first_pass_done = False
        self._message_text = ""
        self._left = 0
        self._traces = [
            (variable, variable.trace_add("write", self._refresh))
            for variable in self.variables
        ]
        self.apply_palette(palette)
        bind_resize_only(self, lambda _event: self._refresh())
        self.bind("<Map>", lambda _event: self._refresh())
        self.bind("<Unmap>", lambda _event: self._cancel())
        self.bind("<Destroy>", self._destroyed)

    def apply_palette(self, palette):
        self.palette = palette
        self.configure(background=palette["surface2"])
        self.itemconfigure(self.metrics_item, fill=palette["muted"])
        self._signature = None
        self._refresh()

    def _refresh(self, *_args):
        width = self.winfo_width()
        metrics, message, warning = (variable.get() for variable in self.variables)
        status = "   |   ".join(filter(None, (warning, message)))
        metric_width = self.font.measure(metrics)
        status_width = self.font.measure(status)
        combined = metric_width + 16 + status_width
        # Reserve enough space to read a complete phrase. On narrower panes,
        # cycle the entire line so every statistic is still reachable.
        if not status and metric_width <= width:
            left = 0
            pinned_metrics = metrics
        elif status and (combined <= width or metric_width <= width * .62):
            left = metric_width + 16
            pinned_metrics = metrics
        else:
            status = "   |   ".join(filter(None, (status, metrics)))
            status_width = self.font.measure(status)
            left = 0
            pinned_metrics = ""
        signature = (width, message, warning)
        if signature != self._signature:
            self._signature = signature
            self._cancel()
            self._offset = 0
            self._first_pass_done = False
        self._overflow = max(0, status_width - max(0, width - left))
        self._left = left
        self._message_text = status
        self.itemconfigure(self.message_item, fill=self.palette["warning" if warning else "muted"])
        self.itemconfigure(self.metrics_item, text=pinned_metrics)
        self._draw()
        if self._overflow and self._job is None and self.winfo_ismapped():
            self._job = self.after(1100, self._step)

    def _draw(self):
        y = self.winfo_height() / 2
        width = self.winfo_width()
        # Clip the moving text behind the fixed statistics using an opaque
        # strip so the statistics remain readable through the whole cycle.
        self.coords(self._mask, 0, 0, self._left, self.winfo_height())
        self.itemconfigure(self._mask, fill=self.palette["surface2"])
        self.tag_raise(self._mask, self.message_item)
        self.tag_raise(self.metrics_item)
        self.coords(self.metrics_item, 0, y)
        if self._overflow:
            self.itemconfigure(self.message_item, anchor="w", text=self._message_text)
            self.coords(self.message_item, self._left - self._offset, y)
        else:
            self.itemconfigure(self.message_item, anchor="e", text=self._message_text)
            self.coords(self.message_item, width, y)

    def _step(self):
        self._job = None
        if not self.winfo_ismapped() or not self._overflow:
            return
        if self._offset == self._overflow:
            self._offset = 0
            delay = 1100
        else:
            self._offset = min(self._overflow, self._offset + max(2, math.ceil(self._overflow / 85)))
            self._first_pass_done |= self._offset == self._overflow
            delay = 1100 if self._offset == self._overflow else 45
        self._draw()
        self._job = self.after(delay, self._step)

    @property
    def reading_message(self) -> bool:
        return bool(self.winfo_ismapped() and self._overflow and not self._first_pass_done)

    def _cancel(self):
        if self._job is not None:
            self.after_cancel(self._job)
            self._job = None

    def _destroyed(self, _event):
        self._cancel()
        for variable, trace in self._traces:
            variable.trace_remove("write", trace)
        self._traces.clear()
        self.variables = ()
        self.font = None
