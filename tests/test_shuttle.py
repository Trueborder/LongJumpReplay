from queue import Queue

from src.config import ShuttleConfig
from src.shuttle_hid import ShuttleHIDPoller, jog_direction, parse_shuttle_packet


def test_shuttlexpress_packet_parser():
    # shuttle=-3, jog=255, buttons 1 and 5 for Xpress
    packet = bytes([0xFD, 0xFF, 0x00, 0x10, 0x01])
    shuttle, jog, buttons = parse_shuttle_packet(packet, 0x0020)
    assert shuttle == -3
    assert jog == 255
    assert buttons == [1, 5]


def test_report_id_is_accepted():
    shuttle, jog, buttons = parse_shuttle_packet(bytes([0, 2, 9, 0, 0x20, 0]), 0x0020)
    assert (shuttle, jog, buttons) == (2, 9, [2])


def test_jog_wrap_direction():
    assert jog_direction(255, 0) == 1
    assert jog_direction(0, 255) == -1
    assert jog_direction(10, 11) == 1
    assert jog_direction(11, 10) == -1



def test_shuttle_settings_route_jog_ring_and_button_press_release():
    events = Queue()
    config = ShuttleConfig(button_map={"hold_playback": 2})
    poller = ShuttleHIDPoller(config, events)
    packets = iter([
        bytes([0, 1, 0, 0x20, 0]),
        bytes([2, 1, 0, 0x20, 0]),
        bytes([2, 1, 0, 0, 0]),
    ])

    class Device:
        def read(self, _length, _timeout):
            packet = next(packets, None)
            if packet is None:
                poller._stop.set()
            return packet

    poller._read_loop(Device(), 0x0020)
    assert [events.get_nowait() for _ in range(events.qsize())] == [
        ("step_frame", 1), ("hold_playback", 1), ("select_attempt", 1), ("hold_playback", 0),
    ]
