from __future__ import annotations

from collections import deque
from concurrent.futures import ThreadPoolExecutor
import json
import mmap
import os
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread
import logging
import struct
import subprocess
import sys
import time
from typing import Callable, Protocol

import cv2
import numpy as np

from .config import BufferConfig, CameraConfig
from .models import CaptureStats, FramePacket
from .ring_buffer import TimeRingBuffer


class VideoSource(Protocol):
    description: str
    def open(self) -> None: ...
    def read(self) -> tuple[bool, np.ndarray | None]: ...
    def close(self) -> None: ...


class LatestFrameStore:
    def __init__(self) -> None:
        self._lock = Lock()
        self._frame: np.ndarray | None = None
        self._timestamp_ns = 0
        self._capture_index = -1

    def update(self, frame: np.ndarray, timestamp_ns: int, capture_index: int) -> None:
        with self._lock:
            self._frame = frame
            self._timestamp_ns = timestamp_ns
            self._capture_index = capture_index

    def get(self) -> tuple[np.ndarray | None, int, int]:
        with self._lock:
            return self._frame, self._timestamp_ns, self._capture_index

    def clear(self) -> None:
        with self._lock:
            self._frame = None
            self._timestamp_ns = 0
            self._capture_index = -1


class SyntheticSource:
    description = "Synthetic 120 fps camera"

    def __init__(self, width: int, height: int, fps: float) -> None:
        self.width, self.height, self.fps = width, height, fps
        self._frame_index = 0
        self._next_deadline = 0.0
        self._closed = Event()
        self._base = self._make_background()

    def _make_background(self) -> np.ndarray:
        frame = np.full((self.height, self.width, 3), 28, dtype=np.uint8)
        for x in range(0, self.width, max(40, self.width // 16)):
            cv2.line(frame, (x, 0), (x, self.height), (45, 45, 45), 1)
        for y in range(0, self.height, max(40, self.height // 10)):
            cv2.line(frame, (0, y), (self.width, y), (45, 45, 45), 1)
        board_x = int(self.width * 0.62)
        cv2.rectangle(frame, (board_x - 5, int(self.height * .15)), (board_x + 5, int(self.height * .85)), (235, 235, 235), -1)
        cv2.line(frame, (board_x, 0), (board_x, self.height), (0, 85, 255), 2)
        cv2.putText(frame, "SYNTHETIC CAMERA", (24, 42), cv2.FONT_HERSHEY_SIMPLEX, .9, (230, 230, 230), 2, cv2.LINE_AA)
        return frame

    def open(self) -> None:
        self._closed.clear()
        self._frame_index = 0
        self._next_deadline = time.perf_counter()

    def read(self) -> tuple[bool, np.ndarray | None]:
        if self._closed.is_set():
            return False, None
        period = 1.0 / self.fps
        now = time.perf_counter()
        if now < self._next_deadline:
            self._closed.wait(self._next_deadline - now)
        elif now - self._next_deadline > .25:
            self._next_deadline = now
        if self._closed.is_set():
            return False, None
        self._next_deadline += period
        frame = self._base.copy()
        phase = (self._frame_index % max(1, int(self.fps * 2))) / max(1.0, self.fps * 2)
        x = int((.08 + .84 * phase) * self.width)
        y = int(self.height * (.55 + .08 * np.sin(phase * np.pi * 4)))
        shoe_w, shoe_h = max(24, self.width // 18), max(10, self.height // 35)
        cv2.rectangle(frame, (x - shoe_w // 2, y - shoe_h // 2), (x + shoe_w // 2, y + shoe_h // 2), (70, 210, 255), -1)
        cv2.putText(frame, f"Frame {self._frame_index:08d} | {self.fps:.1f} fps", (24, self.height - 26), cv2.FONT_HERSHEY_SIMPLEX, .75, (230, 230, 230), 2, cv2.LINE_AA)
        self._frame_index += 1
        return True, frame

    def close(self) -> None:
        self._closed.set()


class OpenCVCameraSource:
    def __init__(self, config: CameraConfig) -> None:
        self.config = config
        self.fps = config.fps
        self.cap: cv2.VideoCapture | None = None
        self.description = f"Camera {config.device_index}"
        self._lock = Lock()

    @staticmethod
    def _backend(name: str) -> int:
        return {"DSHOW": cv2.CAP_DSHOW, "MSMF": cv2.CAP_MSMF, "ANY": cv2.CAP_ANY}.get(name.upper(), cv2.CAP_ANY)

    def open(self) -> None:
        cap = cv2.VideoCapture(self.config.device_index, self._backend(self.config.backend))
        if not cap.isOpened():
            cap.release()
            raise RuntimeError(f"Could not open camera {self.config.device_index} using {self.config.backend}.")
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*self.config.fourcc))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.config.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.config.height)
        cap.set(cv2.CAP_PROP_FPS, self.config.fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, self.config.buffer_size)
        with self._lock:
            self.cap = cap
        width, height = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = float(cap.get(cv2.CAP_PROP_FPS))
        if fps > 0:
            self.fps = fps
        backend = cap.getBackendName() if hasattr(cap, "getBackendName") else self.config.backend
        self.description = f"Camera {self.config.device_index} · {width}×{height} · reported {fps:.1f} fps · {backend}"

    def read(self) -> tuple[bool, np.ndarray | None]:
        with self._lock:
            cap = self.cap
        if cap is None:
            return False, None
        return cap.read()

    def close(self) -> None:
        with self._lock:
            cap, self.cap = self.cap, None
        if cap is not None:
            cap.release()


class NativeMediaFoundationSource:
    """High-speed Windows capture helper using a three-slot shared-memory ring."""

    CONTROL_BYTES = 32
    SLOT_HEADER_BYTES = 32

    def __init__(self, config: CameraConfig) -> None:
        self.config = config
        self.description = f"Native Media Foundation camera {config.device_index}"
        self._process: subprocess.Popen[str] | None = None
        self._mapping: mmap.mmap | None = None
        self._slot_bytes = 0
        self._slots = 0
        self._last_sequence = -1

    @staticmethod
    def _host_candidates() -> list[Path]:
        configured = os.environ.get("LJR_CAPTURE_HOST", "").strip()
        root = Path(__file__).resolve().parents[1]
        executable_root = Path(sys.executable).resolve().parent
        values = [
            Path(configured) if configured else Path("__missing__"),
            executable_root / "native" / "LongJumpReplay.CaptureHost.exe",
            root / "native" / "LongJumpReplay.CaptureHost" / "bin" / "Release" / "net10.0-windows10.0.26100.0" / "LongJumpReplay.CaptureHost.exe",
        ]
        return [path for path in values if path.is_file()]

    def open(self) -> None:
        candidates = self._host_candidates()
        if not candidates:
            raise RuntimeError("Native Media Foundation capture helper is not installed")
        command = [
            str(candidates[0]), "--device", str(self.config.device_index),
            "--width", str(self.config.width), "--height", str(self.config.height),
            "--fps", format(self.config.fps, ".3f"),
        ]
        process = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self._process = process
        if process.stdout is None:
            raise RuntimeError("Native capture helper has no control channel")
        # The helper performs camera negotiation before publishing this line.
        # readline is bounded by terminating the process from close() during
        # application shutdown; camera startup already runs off the UI thread.
        line = process.stdout.readline()
        if not line:
            raise RuntimeError(f"Native capture helper exited with code {process.poll()}")
        message = json.loads(line)
        if message.get("type") != "ready":
            raise RuntimeError("Native capture helper returned an invalid handshake")
        self._slot_bytes = int(message["slotBytes"])
        self._slots = int(message["slots"])
        total = self.CONTROL_BYTES + self._slots * self._slot_bytes
        self._mapping = mmap.mmap(-1, total, tagname=str(message["map"]), access=mmap.ACCESS_READ)
        self.description = str(message.get("source") or self.description)

    def read(self) -> tuple[bool, np.ndarray | None]:
        mapping = self._mapping
        process = self._process
        if mapping is None or process is None:
            return False, None
        deadline = time.perf_counter() + .25
        while time.perf_counter() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"Native capture helper stopped with code {process.returncode}")
            latest = struct.unpack_from("<q", mapping, 16)[0]
            if latest <= self._last_sequence:
                time.sleep(.001)
                continue
            offset = self.CONTROL_BYTES + int(latest % self._slots) * self._slot_bytes
            sequence = struct.unpack_from("<q", mapping, offset)[0]
            _ticks, width, height, length = struct.unpack_from("<qiii", mapping, offset + 8)
            if sequence != latest or length != width * height * 4 or length > self._slot_bytes - self.SLOT_HEADER_BYTES:
                continue
            pixels = np.frombuffer(mapping, dtype=np.uint8, count=length, offset=offset + self.SLOT_HEADER_BYTES)
            frame = pixels.reshape((height, width, 4))[:, :, :3].copy()
            if struct.unpack_from("<q", mapping, offset)[0] != sequence:
                continue
            self._last_sequence = sequence
            self.last_source_sequence = sequence
            self.last_source_timestamp_ticks = _ticks
            return True, frame
        return False, None

    def close(self) -> None:
        mapping, process = self._mapping, self._process
        self._mapping = None; self._process = None
        if mapping is not None:
            mapping.close()
        if process is not None:
            try:
                if process.stdin is not None: process.stdin.write("stop\n"); process.stdin.flush()
                process.wait(timeout=1.5)
            except (OSError, subprocess.TimeoutExpired):
                process.terminate()
                try: process.wait(timeout=.5)
                except subprocess.TimeoutExpired: process.kill()


class NativeThenOpenCVSource:
    """Prefer the direct backend but warn and fall back for this launch."""

    def __init__(self, config: CameraConfig) -> None:
        self.config = config
        self._source: VideoSource = NativeMediaFoundationSource(config)
        self.description = self._source.description

    def open(self) -> None:
        try:
            self._source.open()
            self.description = self._source.description
        except Exception as exc:
            try: self._source.close()
            except Exception: pass
            fallback_config = CameraConfig(**{**self.config.__dict__, "backend": "MSMF"}) if hasattr(self.config, "__dict__") else CameraConfig(
                source_type=self.config.source_type, device_index=self.config.device_index,
                file_path=self.config.file_path, width=self.config.width, height=self.config.height,
                fps=self.config.fps, fourcc=self.config.fourcc, backend="MSMF",
                buffer_size=self.config.buffer_size, loop_file=self.config.loop_file,
                reconnect_seconds=self.config.reconnect_seconds,
            )
            self._source = OpenCVCameraSource(fallback_config)
            self._source.open()
            self.description = f"⚠ Native backend unavailable ({exc}); fallback · {self._source.description}"

    @property
    def last_source_sequence(self) -> int | None:
        return getattr(self._source, 'last_source_sequence', None)

    @property
    def last_source_timestamp_ticks(self) -> int | None:
        return getattr(self._source, 'last_source_timestamp_ticks', None)

    def read(self) -> tuple[bool, np.ndarray | None]: return self._source.read()
    def close(self) -> None: self._source.close()


class VideoFileSource:
    def __init__(self, path: str, loop: bool) -> None:
        self.path, self.loop = Path(path), loop
        self.cap: cv2.VideoCapture | None = None
        self.description = f"File {self.path.name}"
        self.fps = 30.0
        self._next_deadline = 0.0
        self._closed = Event()

    def open(self) -> None:
        if not self.path.exists():
            raise FileNotFoundError(f"Video file does not exist: {self.path}")
        self.cap = cv2.VideoCapture(str(self.path))
        if not self.cap.isOpened():
            raise RuntimeError(f"Could not open video: {self.path}")
        fps = float(self.cap.get(cv2.CAP_PROP_FPS))
        self.fps = fps if fps > 0 else 30.0
        self._next_deadline = time.perf_counter()
        self._closed.clear()
        width, height = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.description = f"File {self.path.name} · {width}×{height} · {self.fps:.1f} fps"

    def read(self) -> tuple[bool, np.ndarray | None]:
        cap = self.cap
        if cap is None or self._closed.is_set():
            return False, None
        now = time.perf_counter()
        if now < self._next_deadline:
            self._closed.wait(self._next_deadline - now)
        elif now - self._next_deadline > .25:
            self._next_deadline = now
        if self._closed.is_set():
            return False, None
        self._next_deadline += 1.0 / self.fps
        ok, frame = cap.read()
        if ok:
            return True, frame
        # A corrupt packet can advance the decoder without producing an image.
        # Try to recover within this read before treating it as the end of file.
        deadline = time.perf_counter() + .75
        position = cap.get(cv2.CAP_PROP_POS_FRAMES)
        for _ in range(512):
            if self._closed.is_set() or time.perf_counter() >= deadline:
                break
            ok, frame = cap.read()
            if ok:
                return True, frame
            advanced = cap.get(cv2.CAP_PROP_POS_FRAMES)
            if advanced <= position:
                break
            position = advanced
        if self._closed.is_set():
            return False, None
        if self.loop:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            return cap.read()
        return False, None

    def request_stop(self) -> None:
        self._closed.set()

    def close(self) -> None:
        self._closed.set()
        if self.cap is not None:
            self.cap.release()
            self.cap = None


class CaptureEngine:
    def __init__(self, camera_config: CameraConfig, buffer_config: BufferConfig, ring_buffer: TimeRingBuffer, *, buffer_enabled: bool = True) -> None:
        self.camera_config, self.buffer_config, self.ring_buffer = camera_config, buffer_config, ring_buffer
        self.buffer_enabled = bool(buffer_enabled)
        self._packet_listener: Callable[[FramePacket], None] | None = None
        self._automatic_frame_listener: Callable[[np.ndarray, int], bool] | None = None
        self.latest = LatestFrameStore()
        self._raw_budget = min(128 * 1024**2, buffer_config.max_memory_mb * 1024**2 // 4)
        expected_bytes = max(1, camera_config.width * camera_config.height * 3)
        queue_limit = max(1, min(buffer_config.encoder_queue_size, self._raw_budget // expected_bytes))
        self._raw_queue: Queue[tuple] = Queue(maxsize=queue_limit)
        self._source_drops = 0
        self._shutdown_discards = 0
        self._next_capture_index = 0
        self._stop_event = Event()
        self._capture_thread: Thread | None = None
        self._encoder_thread: Thread | None = None
        self._source_lock = Lock()
        self._current_source: VideoSource | None = None
        self._stats_lock = Lock()
        self._captured_frames = self._encoded_frames = self._queue_drops = 0
        self._read_failures = self._encode_failures = 0
        self._capture_fps = self._encode_fps = self._average_encode_ms = 0.0
        self._target_fps = None if camera_config.source_type == "file" else camera_config.fps
        self._source_description = "Disconnected"
        self._last_error = ""
        self._capture_times: deque[float] = deque()
        self._encode_times: deque[float] = deque()
        self._encode_duration_sum_ms = 0.0
        self._logger = logging.getLogger("long_jump_replay.capture")

    def set_buffer_enabled(self, enabled: bool) -> None:
        self.buffer_enabled = bool(enabled)

    def set_packet_listener(self, listener: Callable[[FramePacket], None] | None) -> None:
        self._packet_listener = listener

    def set_automatic_frame_listener(self, listener: Callable[[np.ndarray, int], bool]) -> None:
        self._automatic_frame_listener = listener

    def _make_source(self) -> VideoSource:
        if self.camera_config.source_type == "synthetic":
            return SyntheticSource(self.camera_config.width, self.camera_config.height, self.camera_config.fps)
        if self.camera_config.source_type == "file":
            return VideoFileSource(self.camera_config.file_path, self.camera_config.loop_file)
        if self.camera_config.backend == "MF_NATIVE":
            return NativeThenOpenCVSource(self.camera_config)
        return OpenCVCameraSource(self.camera_config)

    @property
    def is_running(self) -> bool:
        return bool(self._capture_thread and self._capture_thread.is_alive())

    def start(self) -> None:
        if self.is_running:
            return
        if self._encoder_thread and self._encoder_thread.is_alive():
            with self._stats_lock:
                self._last_error = "Previous encoder is still stopping."
            return
        self._stop_event.clear()
        self._capture_thread = Thread(target=self._capture_loop, name="capture", daemon=True)
        self._encoder_thread = Thread(target=self._encoder_loop, name="jpeg-encoder", daemon=True)
        self._encoder_thread.start()
        self._capture_thread.start()
        self._logger.info("capture_started", extra={"event_data": {"event": "capture_started", "source_type": self.camera_config.source_type}})

    def stop(self, timeout: float = 2.5) -> list[str]:
        """Stop without allowing a broken camera driver to trap the GUI forever."""
        self._stop_event.set()
        with self._source_lock:
            source = self._current_source
        if isinstance(source, (VideoFileSource, OpenCVCameraSource, NativeThenOpenCVSource)):
            # OpenCV backends must be released by the thread performing read.
            # Releasing DirectShow from here can corrupt its native heap while
            # read() is still in progress. A blocked driver may outlive timeout.
            if isinstance(source, VideoFileSource):
                source.request_stop()
        elif source is not None:
            try:
                source.close()  # release() usually unblocks DirectShow/MSMF read
            except Exception:
                pass
        # Shutdown is not the time to JPEG-encode a stale queue. Discard queued
        # frames so the encoder thread can leave promptly even on a slower PC.
        while True:
            try:
                self._raw_queue.get_nowait()
                self._raw_queue.task_done()
                with self._stats_lock:
                    self._shutdown_discards += 1
            except Empty:
                break
        deadline = time.perf_counter() + max(.1, timeout)
        alive: list[str] = []
        for thread in (self._capture_thread, self._encoder_thread):
            if thread and thread.is_alive():
                thread.join(max(0.0, deadline - time.perf_counter()))
                if thread.is_alive():
                    alive.append(thread.name)
        if not alive:
            while True:
                try:
                    self._raw_queue.get_nowait()
                    self._raw_queue.task_done()
                except Empty:
                    break
                with self._stats_lock:
                    self._shutdown_discards += 1
        self._logger.info("capture_stopped", extra={"event_data": {"event": "capture_stopped", "alive_workers": alive}})
        return alive

    @staticmethod
    def _rolling_fps(times: deque[float], now: float, window: float = 1.5) -> float:
        times.append(now)
        cutoff = now - window
        while times and times[0] < cutoff:
            times.popleft()
        if len(times) < 2:
            return 0.0
        elapsed = times[-1] - times[0]
        return (len(times) - 1) / elapsed if elapsed > 0 else 0.0

    def _capture_loop(self) -> None:
        capture_index = self._next_capture_index
        while not self._stop_event.is_set():
            source = self._make_source()
            with self._source_lock:
                self._current_source = source
            try:
                source.open()
                source_fps = getattr(source, "fps", self.camera_config.fps)
                automatic_cadence = max(1, int(source_fps / 30))
                with self._stats_lock:
                    self._source_description, self._last_error = source.description, ""
                    if self.camera_config.source_type == "file":
                        self._target_fps = source_fps
                self._logger.info("camera_opened", extra={"event_data": {"event": "camera_opened", "source": source.description}})
                consecutive_failures = 0
                previous_source_sequence = None
                while not self._stop_event.is_set():
                    ok, frame = source.read()
                    if self._stop_event.is_set():
                        break
                    timestamp_ns = time.monotonic_ns()
                    wall_time_ns = time.time_ns()
                    if not ok or frame is None:
                        consecutive_failures += 1
                        with self._stats_lock:
                            self._read_failures += 1
                        if consecutive_failures >= 30:
                            raise RuntimeError("Camera returned 30 invalid frames in a row.")
                        time.sleep(.002)
                        continue
                    consecutive_failures = 0
                    source_sequence = getattr(source, 'last_source_sequence', None)
                    source_ticks = getattr(source, 'last_source_timestamp_ticks', None)
                    if source_sequence is not None and previous_source_sequence is not None:
                        gap = max(0, source_sequence - previous_source_sequence - 1)
                        with self._stats_lock:
                            self._source_drops += gap
                    previous_source_sequence = source_sequence
                    self.latest.update(frame, timestamp_ns, capture_index)
                    with self._stats_lock:
                        self._captured_frames += 1
                        self._capture_fps = self._rolling_fps(self._capture_times, time.perf_counter())
                    listener = self._automatic_frame_listener
                    auto_enabled = listener is not None and listener(frame, timestamp_ns)
                    cadence = self.buffer_config.store_every_nth_frame
                    if auto_enabled:
                        # At slow source rates even one skipped frame can hide
                        # the plant. Keep enough original frames for advice.
                        cadence = min(cadence, automatic_cadence)
                    if (self.buffer_enabled or self._packet_listener is not None) and capture_index % cadence == 0:
                        item = (capture_index, timestamp_ns, wall_time_ns, frame, source_sequence, source_ticks)
                        # Negotiated dimensions can differ from requested ones.
                        while self._raw_queue.qsize() and (self._raw_queue.qsize() + 1) * frame.nbytes > self._raw_budget:
                            try:
                                self._raw_queue.get_nowait(); self._raw_queue.task_done()
                            except Empty:
                                break
                            with self._stats_lock:
                                self._queue_drops += 1
                        try:
                            self._raw_queue.put_nowait(item)
                        except Full:
                            try:
                                self._raw_queue.get_nowait(); self._raw_queue.task_done()
                            except Empty:
                                pass
                            try:
                                self._raw_queue.put_nowait(item)
                            except Full:
                                pass
                            with self._stats_lock:
                                self._queue_drops += 1
                    capture_index += 1
                    self._next_capture_index = capture_index
            except Exception as exc:
                if not self._stop_event.is_set():
                    with self._stats_lock:
                        self._last_error = str(exc)
                        self._source_description = "Reconnecting camera…"
                    self._logger.warning("camera_read_failure", extra={"event_data": {"event": "camera_read_failure", "error": str(exc)}})
            finally:
                try:
                    source.close()
                except Exception:
                    pass
                with self._source_lock:
                    if self._current_source is source:
                        self._current_source = None
            if self._stop_event.is_set() or self.camera_config.source_type != "camera":
                break
            self._stop_event.wait(max(.1, self.camera_config.reconnect_seconds))

    def _encode_frame(self, item: tuple, params: list[int]):
        capture_index, timestamp_ns, wall_time_ns, frame, source_sequence, source_ticks = item
        started = time.perf_counter()
        ok, encoded = cv2.imencode(".jpg", frame, params)
        if not ok:
            raise RuntimeError("JPEG encoding failed")
        height, width = frame.shape[:2]
        packet = FramePacket(0, timestamp_ns, encoded.tobytes(), width, height, wall_time_ns,
                             capture_index, source_sequence, source_ticks)
        return packet, (time.perf_counter() - started) * 1000

    def _publish_encoded(self, result) -> None:
        packet, elapsed_ms = result
        if self.buffer_enabled:
            packet = self.ring_buffer.append(
                packet.timestamp_ns, packet.jpeg, packet.width, packet.height, packet.wall_time_ns,
                capture_index=packet.capture_index, source_sequence=packet.source_sequence,
                source_timestamp_ticks=packet.source_timestamp_ticks,
            )
        listener = self._packet_listener
        if listener is not None:
            listener(packet)
        with self._stats_lock:
            self._encoded_frames += 1
            self._encode_duration_sum_ms += elapsed_ms
            self._average_encode_ms = self._encode_duration_sum_ms / self._encoded_frames
            self._encode_fps = self._rolling_fps(self._encode_times, time.perf_counter())

    def _encoder_loop(self) -> None:
        params = [cv2.IMWRITE_JPEG_QUALITY, self.buffer_config.jpeg_quality]
        pixels = self.camera_config.width * self.camera_config.height
        parallel = 1
        if self.camera_config.fps >= 200 and pixels >= 1280 * 720:
            parallel = 3 if pixels >= 1920 * 1080 and (os.cpu_count() or 1) >= 8 else 2
        if parallel == 1:
            while not self._stop_event.is_set() or not self._raw_queue.empty():
                try:
                    item = self._raw_queue.get(timeout=.1)
                except Empty:
                    continue
                try:
                    self._publish_encoded(self._encode_frame(item, params))
                except Exception as exc:
                    with self._stats_lock:
                        self._encode_failures += 1
                        self._last_error = f"JPEG encoder error: {exc}"
                finally:
                    self._raw_queue.task_done()
            return
        pending = deque()
        with ThreadPoolExecutor(max_workers=parallel, thread_name_prefix="jpeg-packet") as pool:
            while not self._stop_event.is_set() or pending or not self._raw_queue.empty():
                if len(pending) < parallel:
                    try:
                        item = self._raw_queue.get(timeout=.002 if pending else .1)
                    except Empty:
                        pass
                    else:
                        pending.append(pool.submit(self._encode_frame, item, params))
                if not pending or (len(pending) < parallel and not pending[0].done() and not self._stop_event.is_set()):
                    continue
                try:
                    self._publish_encoded(pending.popleft().result())
                except Exception as exc:
                    with self._stats_lock:
                        self._encode_failures += 1
                        self._last_error = f"JPEG encoder error: {exc}"
                finally:
                    self._raw_queue.task_done()

    def stats(self) -> CaptureStats:
        with self._stats_lock:
            return CaptureStats(
                self._captured_frames, self._encoded_frames, self._capture_fps, self._encode_fps,
                self._queue_drops, self._read_failures, self._encode_failures,
                self._average_encode_ms, self._raw_queue.qsize(), self._source_description, self._last_error,
                target_fps=self._target_fps, source_drops=self._source_drops, shutdown_discards=self._shutdown_discards,
            )
