import cv2
import numpy as np

from threading import Event, current_thread

from src.capture import CaptureEngine, VideoFileSource
from src.config import BufferConfig, CameraConfig
from src.ring_buffer import TimeRingBuffer


def test_corrupt_file_packets_do_not_rewind_or_hide_next_frame():
    frame = np.ones((8, 8, 3), np.uint8)

    class Decoder:
        position = 1
        rewound = False

        def read(self):
            self.position += 1
            return (True, frame) if self.position == 4 else (False, None)

        def get(self, prop):
            assert prop == cv2.CAP_PROP_POS_FRAMES
            return self.position

        def set(self, *_):
            self.rewound = True

    decoder = Decoder()
    source = VideoFileSource("camera.avi", loop=True)
    source.cap = decoder
    ok, recovered = source.read()
    assert ok and recovered is frame
    assert not decoder.rewound


def test_file_end_without_loop_remains_end_of_file():
    class Decoder:
        reads = 0

        def read(self):
            self.reads += 1
            return False, None

        def get(self, _prop):
            return 5

    source = VideoFileSource("camera.avi", loop=False)
    source.cap = Decoder()
    assert source.read() == (False, None)
    assert source.cap.reads == 2



def test_file_capture_shutdown_leaves_decoder_release_on_the_reader_thread(monkeypatch):
    reading, finish_read, released = Event(), Event(), Event()
    threads = {}

    class Decoder:
        def read(self):
            threads["read"] = current_thread()
            reading.set()
            finish_read.wait(2)
            return False, None

        def release(self):
            threads["release"] = current_thread()
            released.set()

    source = VideoFileSource("camera.avi", loop=False)
    source.cap = Decoder()
    source.fps = 25.0
    monkeypatch.setattr(source, "open", lambda: None)
    engine = CaptureEngine(CameraConfig(source_type="file", fps=120), BufferConfig(), TimeRingBuffer(1, 16))
    monkeypatch.setattr(engine, "_make_source", lambda: source)
    engine.start()
    try:
        assert reading.wait(1)
        assert engine.stats().target_fps == 25.0
        assert "capture" in engine.stop(timeout=.1)
        assert not released.is_set()
    finally:
        finish_read.set()
        engine.stop(timeout=1)
    assert released.is_set()
    assert threads["release"] is threads["read"]
