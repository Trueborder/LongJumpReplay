import time
from pathlib import Path
from threading import Event

import cv2
import numpy as np

from src.capture import CaptureEngine
from src.config import BufferConfig, CameraConfig
from src.exporter import decode_packet
from src.models import FramePacket, MediaFrame
from src.packet_archive import read_packet_image, store_packets
from src.replay_seek import ReplaySeek
from src.ring_buffer import TimeRingBuffer


def test_indexed_avi_retains_original_frames_and_random_access(tmp_path):
    packets = []
    for index in range(10):
        image = np.full((90, 160, 3), (index * 17, index * 9, index * 23), np.uint8)
        ok, data = cv2.imencode(".jpg", image)
        assert ok
        packets.append(FramePacket(index, index * 8_333_333, data.tobytes(), 160, 90))
    result = store_packets(packets, tmp_path, "original")
    assert result.frame_count == len(packets)
    for index in (9, 0, 5, 1, 8):
        assert np.array_equal(read_packet_image(result.video_path, index), decode_packet(packets[index]))
    cap = cv2.VideoCapture(str(result.video_path))
    try:
        assert cap.isOpened()
        assert int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) == len(packets)
        assert cap.read()[0]
    finally:
        cap.release()


def test_disabled_retention_skips_encoder_without_consumers():
    ring = TimeRingBuffer(2, 128)
    capture = CaptureEngine(CameraConfig(source_type="synthetic", width=320, height=180, fps=60),
                            BufferConfig(), ring, buffer_enabled=False)
    capture.start()
    try:
        time.sleep(.25)
        assert capture.stats().captured_frames > 0
        assert capture.stats().encoded_frames == 0
        assert len(ring) == 0
    finally:
        assert not capture.stop()


def test_parallel_encoder_retains_capture_order():
    ring = TimeRingBuffer(2, 128)
    capture = CaptureEngine(CameraConfig(source_type="synthetic", width=1280, height=720, fps=240),
                            BufferConfig(), ring)
    capture.start()
    try:
        time.sleep(.4)
    finally:
        assert not capture.stop()
    indices = [packet.capture_index for packet in ring.all_packets()]
    assert len(indices) > 10
    assert indices == sorted(set(indices))


def test_seek_discards_superseded_completion():
    worker = ReplaySeek()
    entered, finish = Event(), Event()
    def old_read():
        entered.set()
        assert finish.wait(2)
        return MediaFrame(None, 1, 1, 3, 120)
    def new_read():
        return MediaFrame(None, 2, 2, 3, 120)
    try:
        assert worker.request(("attempt", 1), old_read) is None
        assert entered.wait(1)
        assert worker.request(("attempt", 2), new_read) is None
        finish.set()
        deadline = time.monotonic() + 2
        result = None
        while result is None and time.monotonic() < deadline:
            result = worker.request(("attempt", 2), new_read)
            time.sleep(.01)
        assert result is not None and result.timestamp_ns == 2
    finally:
        finish.set()
        assert not worker.stop()
