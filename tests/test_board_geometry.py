import cv2
import numpy as np

from src.board_geometry import curved_foul_mask, detect_partial_board
from src.top_view_projection import detect_board_corners, detect_foul_line


def _bowed_board():
    height, width = 300, 540
    frame = np.full((height, width, 3), (50, 75, 156), np.uint8)
    for y in range(261):
        t = y / 260
        edge = round(343 - 39 * t * (1 - t))
        frame[y, 277 - y // 2:edge] = (222, 220, 207)
        frame[y, edge:edge + 40 + y // 20] = (49, 50, 53)
        frame[y, edge + 40 + y // 20:edge + 48 + y // 20] = (224, 222, 209)
    return frame


def test_finds_clipped_board_and_both_strip_edges_despite_a_tight_previous_roi():
    frame = _bowed_board()
    roi = (.30, 0, .61, .52)
    partial = detect_partial_board(frame, roi)
    assert partial is not None
    board, strip = partial
    assert board[:, 1].min() <= 2
    assert board[:, 1].max() >= 250
    assert np.allclose(np.sort(strip[:, 0]), (343, 343, 383, 396), atol=5)

    corners = detect_board_corners(frame, roi)
    assert corners is not None
    line = detect_foul_line(frame, corners)
    assert line is not None
    assert all(abs(x - 343) < 5 for x, _ in line)


def test_foul_mask_follows_bowed_edge_without_moving_confirmed_endpoints():
    frame = _bowed_board()
    line = np.asarray(((343, 0), (343, 260)), np.float32)
    strip = np.asarray(((343, 0), (343, 260), (396, 260), (383, 0)), np.float32)
    mask = curved_foul_mask(frame, strip, line)
    assert mask[130, 336] == 1
    assert mask[130, 330] == 0
    assert mask[0, 342] == 0
    assert mask[260, 342] == 0


def test_foul_mask_uses_confirmed_geometry_when_no_edge_is_visible():
    frame = np.full((300, 540, 3), 150, np.uint8)
    strip = np.asarray(((343, 0), (343, 260), (396, 260), (383, 0)), np.float32)
    mask = curved_foul_mask(frame, strip, strip[:2])
    expected = np.zeros(frame.shape[:2], np.uint8)
    cv2.fillConvexPoly(expected, strip.astype(np.int32), 1)
    assert np.array_equal(mask, expected)
