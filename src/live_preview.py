"""Latest-only live preview preparation, with no Tk calls in the worker."""
from __future__ import annotations

from dataclasses import dataclass
from threading import Condition, Thread

import cv2
import numpy as np


@dataclass(frozen=True, slots=True)
class PreviewFrame:
    capture: object
    index: int
    timestamp_ns: int
    original: np.ndarray
    preview: np.ndarray
    images: dict[tuple[int, int], np.ndarray]


class LivePreviewPreparer:
    def __init__(self) -> None:
        self._condition = Condition()
        self._pending = None
        self._result: PreviewFrame | None = None
        self._stopping = False
        self._thread: Thread | None = None

    def submit(self, capture, index: int, timestamp_ns: int, frame: np.ndarray, scale: float,
               targets: tuple[tuple[int, int], ...]) -> None:
        with self._condition:
            if self._stopping:
                return
            if self._thread is None:
                self._thread = Thread(target=self._loop, name="live-preview", daemon=True)
                self._thread.start()
            self._pending = (capture, index, timestamp_ns, frame, scale, targets)
            self._condition.notify()

    def take(self) -> PreviewFrame | None:
        with self._condition:
            result, self._result = self._result, None
            return result

    def stop(self, timeout: float = .8) -> list[str]:
        with self._condition:
            self._stopping = True
            self._pending = None
            self._result = None
            self._condition.notify()
        if self._thread is None:
            return []
        self._thread.join(timeout)
        return [self._thread.name] if self._thread.is_alive() else []

    def _loop(self) -> None:
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._stopping or self._pending is not None)
                if self._stopping:
                    return
                capture, index, timestamp_ns, frame, scale, targets = self._pending
                self._pending = None
            try:
                h, w = frame.shape[:2]
                preview = frame if scale >= .995 else cv2.resize(
                    frame, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
                h, w = preview.shape[:2]
                images = {}
                for width, height in set(targets):
                    fit = max(.05, min(width / w, height / h))
                    size = (max(1, round(w * fit)), max(1, round(h * fit)))
                    resized = cv2.resize(preview, size,
                                         interpolation=cv2.INTER_AREA if fit < 1 else cv2.INTER_LINEAR)
                    images[(width, height)] = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
                result = PreviewFrame(capture, index, timestamp_ns, frame, preview, images)
            except Exception:
                # Fall back to the original frame; the canvas can prepare it.
                result = PreviewFrame(capture, index, timestamp_ns, frame, frame, {})
            with self._condition:
                if not self._stopping:
                    self._result = result
