"""Single latest-request replay worker. Tk only polls completed immutable results."""
from __future__ import annotations

from threading import Condition, Thread
from typing import Callable

from .models import MediaFrame


class ReplaySeek:
    def __init__(self) -> None:
        self._condition = Condition()
        self._key = None
        self._generation = 0
        self._pending = None
        self._result = None
        self._stopping = False
        self._thread: Thread | None = None

    def request(self, key: tuple, read: Callable[[], MediaFrame]) -> MediaFrame | None:
        with self._condition:
            if self._stopping:
                return None
            if self._thread is None:
                self._thread = Thread(target=self._loop, name="replay-seek", daemon=True)
                self._thread.start()
            if key != self._key:
                self._key = key
                self._generation += 1
                self._result = None
                self._pending = (self._generation, read)
                self._condition.notify()
            if self._result is not None:
                return self._result
            return None

    def invalidate(self) -> None:
        with self._condition:
            self._key = None
            self._generation += 1
            self._pending = None
            self._result = None

    def stop(self, timeout: float = .8) -> list[str]:
        with self._condition:
            self._stopping = True
            self._pending = None
            self._result = None
            self._condition.notify()
        thread = self._thread
        if thread is None:
            return []
        thread.join(timeout)
        return [thread.name] if thread.is_alive() else []

    def _loop(self) -> None:
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._stopping or self._pending is not None)
                if self._stopping:
                    return
                generation, read = self._pending
                self._pending = None
            try:
                result = read()
            except Exception:
                result = MediaFrame(None, 0, 0, 0, 0.0)
            with self._condition:
                if not self._stopping and generation == self._generation:
                    self._result = result
