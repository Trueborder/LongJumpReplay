from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Sequence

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
    prepare_board_evidence_renderer,
)


MOTION_POST_SECONDS = .16


@dataclass(frozen=True, slots=True)
class ProjectionMotionFrame:
    image: np.ndarray
    frame_index: int
    timestamp_ns: int


@dataclass(frozen=True, slots=True)
class ProjectionPreview:
    frame_index: int
    timestamp_ns: int
    image: np.ndarray | None = None
    message_key: str = ""
    motion: tuple[ProjectionMotionFrame, ...] = ()


def build_projection_preview(
    read_frame: Callable[[int], MediaFrame],
    frame_index: int,
    fps: float,
    roi: Sequence[float],
    stored: ProjectionCalibration | None,
    camera_signature: str,
    foul_area: Sequence[Sequence[float]],
    *,
    on_progress: Callable[[int], None],
    include_motion: bool = False,
    reference_frame_index: int | None = None,
) -> ProjectionPreview:
    media = read_frame(frame_index)
    frame, index, timestamp = media.frame_bgr, media.frame_index, media.timestamp_ns
    if frame is None:
        return ProjectionPreview(index, timestamp, message_key="projection.no_decodable")
    height, width = frame.shape[:2]
    on_progress(20)
    references = []
    reference = index if reference_frame_index is None else reference_frame_index
    previous_indices = dict.fromkeys(max(0, reference - max(1, round(fps * s))) for s in (.64, .48, .32))
    previous_indices.pop(reference, None)
    for loaded, previous in enumerate(previous_indices, 1):
        image = frame if previous == index else read_frame(previous).frame_bgr
        if image is not None and image.shape == frame.shape:
            references.append(image)
        on_progress(20 + 30 * loaded // len(previous_indices))
    if len(references) > 1:
        background = np.median(references, axis=0).astype(np.uint8)
    elif references:
        background = references[0]
    else:
        source = frame if reference == index else read_frame(reference).frame_bgr
        background = source if source is not None and source.shape == frame.shape else frame
    on_progress(55)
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
            return ProjectionPreview(index, timestamp, message_key="projection.preview_needs_calibration")
        calibration = create_projection_calibration(board, line, (width, height), camera_signature)
    render = prepare_board_evidence_renderer((width, height), calibration, band, (), background=background)
    image = render(frame)
    on_progress(80)
    motion = []
    if include_motion:
        # Keep the decisive frame in the sequence even when sampling fast inputs.
        fps = max(1.0, fps)
        step = max(1, round(fps / 25))
        before = min(index, round(.32 * fps))
        after = min(media.frame_count - index - 1, round(MOTION_POST_SECONDS * fps))
        indices = [*range(index - (before // step) * step, index, step),
                   index, *range(index + step, index + after + 1, step)]
        for done, position in enumerate(indices, 1):
            item = media if position == index else read_frame(position)
            source = item.frame_bgr
            if source is not None and item.frame_index == position and source.shape == frame.shape:
                projected = image if position == index else render(source)
                motion.append(ProjectionMotionFrame(projected, item.frame_index, item.timestamp_ns))
            on_progress(80 + 20 * done // len(indices))
    else:
        on_progress(100)
    return ProjectionPreview(index, timestamp, image, motion=tuple(motion))
