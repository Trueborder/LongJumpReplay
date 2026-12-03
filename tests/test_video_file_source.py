import cv2
import numpy as np

from src.capture import VideoFileSource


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
