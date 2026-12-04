from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Sequence

import cv2
import numpy as np

from .board_geometry import detect_partial_board
from .models import MediaFrame
from .top_view_projection import (
    ProjectionCalibration,
    calibration_matches,
    create_projection_calibration,
    detect_board_corners,
    detect_foul_line,
    foul_line_from_area_px,
    render_board_evidence,
)


@dataclass(frozen=True, slots=True)
class ProjectionPreview:
    frame_index: int
    timestamp_ns: int
    image: np.ndarray | None = None
    message_key: str = ""
    thumbnail: np.ndarray | None = None


def build_projection_preview(
    read_frame: Callable[[int], MediaFrame],
    frame_index: int,
    fps: float,
    roi: Sequence[float],
    stored: ProjectionCalibration | None,
    camera_signature: str,
    foul_area: Sequence[Sequence[float]],
    *,
    project: bool = True,
) -> ProjectionPreview:
    media = read_frame(frame_index)
    frame, index, timestamp = media.frame_bgr, media.frame_index, media.timestamp_ns
    if frame is None:
        return ProjectionPreview(index, timestamp, message_key="projection.no_decodable")
    height, width = frame.shape[:2]
    thumbnail = cv2.resize(frame, (120, max(1, round(120 * height / width))), interpolation=cv2.INTER_AREA)
    if not project:
        return ProjectionPreview(index, timestamp, thumbnail=thumbnail)
    references = []
    for previous in dict.fromkeys(max(0, index - max(1, round(fps * s))) for s in (.64, .48, .32)):
        if previous == index:
            continue
        image = read_frame(previous).frame_bgr
        if image is not None and image.shape == frame.shape:
            references.append(image)
    background = np.median(references, axis=0).astype(np.uint8) if len(references) > 1 else (
        references[0] if references else frame
    )
    if calibration_matches(stored, camera_signature, (width, height)):
        assert stored is not None
        calibration = stored
        band = np.asarray(foul_area, np.float32).reshape(-1, 2) * (width, height)
    else:
        partial = detect_partial_board(background, roi)
        if partial is not None:
            board, band = partial
            line = foul_line_from_area_px(band, board)
        else:
            board = detect_board_corners(background, roi, allow_partial=False)
            line = detect_foul_line(background, board, allow_partial=False) if board is not None else None
            band = ()
        if board is None or line is None:
            return ProjectionPreview(index, timestamp, message_key="projection.preview_needs_calibration", thumbnail=thumbnail)
        calibration = create_projection_calibration(board, line, (width, height), camera_signature)
    image = render_board_evidence(frame, calibration, band, (), background=background)
    return ProjectionPreview(index, timestamp, image, thumbnail=thumbnail)
