import time
from threading import Event

from src.capture import CaptureEngine, OpenCVCameraSource
from src.config import BufferConfig, CameraConfig
from src.ring_buffer import TimeRingBuffer


def test_stopping_blocked_opencv_read_does_not_release_from_another_thread():
    entered, finish = Event(), Event()
    closed = []

    class BlockingCamera(OpenCVCameraSource):
        def open(self):
            pass

        def read(self):
            entered.set()
            finish.wait(3)
            return False, None

        def close(self):
            from threading import current_thread
            closed.append(current_thread().name)

    camera = CameraConfig(source_type="camera")
    engine = CaptureEngine(camera, BufferConfig(), TimeRingBuffer(2, 128))
    engine._make_source = lambda: BlockingCamera(camera)
    engine.start()
    assert entered.wait(2)
    assert "capture" in engine.stop(timeout=.1)
    assert closed == []
    finish.set()
    engine._capture_thread.join(2)
    assert closed == ["capture"]


def test_synthetic_capture_stops_cleanly():
    camera = CameraConfig(source_type='synthetic', width=320, height=180, fps=120)
    buffer_config = BufferConfig(duration_seconds=2, max_memory_mb=256, encoder_queue_size=64)
    ring = TimeRingBuffer(2, 256)
    engine = CaptureEngine(camera, buffer_config, ring)
    engine.start()
    time.sleep(1.1)
    alive = engine.stop(timeout=2)
    assert alive == []
    assert engine.stats().capture_fps > 90
    assert len(ring) > 50


def test_capture_keeps_the_live_buffer_enabled():
    camera = CameraConfig(source_type='synthetic', width=160, height=90, fps=60)
    buffer_config = BufferConfig(duration_seconds=2, max_memory_mb=128, encoder_queue_size=64)
    ring = TimeRingBuffer(2, 128)
    engine = CaptureEngine(camera, buffer_config, ring, buffer_enabled=True)
    engine.start()
    time.sleep(.35)
    alive = engine.stop(timeout=2)
    assert alive == []
    assert len(ring) > 0
