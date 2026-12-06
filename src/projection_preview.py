from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock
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
    prepare_board_evidence_renderer,
)


MOTION_POST_SECONDS = .16
PREFETCH_SECONDS = .2
PROJECTION_CACHE_BYTES = 96 * 1024 * 1024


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


class ProjectionFrameCache:
    """One attempt's rectification and a bounded set of projected frames."""

    def __init__(self) -> None:
        self.renderer: Callable[[np.ndarray], np.ndarray] | None = None
        self.frame_shape: tuple[int, ...] | None = None
        self._images: OrderedDict[int, ProjectionMotionFrame] = OrderedDict()
        self._bytes = 0
        self._lock = Lock()

    def get(self, index: int) -> ProjectionMotionFrame | None:
        with self._lock:
            frame = self._images.get(index)
            if frame is not None:
                self._images.move_to_end(index)
            return frame

    def missing(self, indices: tuple[int, ...]) -> tuple[int, ...]:
        with self._lock:
            return tuple(index for index in indices if index not in self._images)

    def project(self, read_frame: Callable[[int], MediaFrame], index: int,
                media: MediaFrame | None = None) -> ProjectionMotionFrame | None:
        frame = self.get(index)
        if frame is not None:
            return frame
        if self.renderer is None:
            return None
        item = read_frame(index) if media is None else media
        source = item.frame_bgr
        if source is None or item.frame_index != index or source.shape != self.frame_shape:
            return None
        frame = ProjectionMotionFrame(self.renderer(source), index, item.timestamp_ns)
        with self._lock:
            self._images[index] = frame
            self._bytes += frame.image.nbytes
            while self._bytes > PROJECTION_CACHE_BYTES and len(self._images) > 1:
                _, oldest = self._images.popitem(last=False)
                self._bytes -= oldest.image.nbytes
        return frame


def projection_neighbours(index: int, frame_count: int, fps: float) -> tuple[int, ...]:
    radius = max(1, round(PREFETCH_SECONDS * fps))
    return tuple(
        neighbour for distance in range(1, radius + 1)
        for neighbour in (index + distance, index - distance)
        if 0 <= neighbour < frame_count
    )


def _projection_renderer(
    read_frame: Callable[[int], MediaFrame],
    media: MediaFrame,
    reference: int,
    fps: float,
    roi: Sequence[float],
    stored: ProjectionCalibration | None,
    camera_signature: str,
    foul_area: Sequence[Sequence[float]],
    on_progress: Callable[[int], None],
    show_foul_line: bool,
) -> Callable[[np.ndarray], np.ndarray] | None:
    frame, index = media.frame_bgr, media.frame_index
    height, width = frame.shape[:2]
    references = []
    previous_indices = dict.fromkeys(max(0, reference - max(1, round(fps * s))) for s in (.64, .48, .32))
    previous_indices.pop(reference, None)
    for loaded, previous in enumerate(previous_indices, 1):
        image = frame if previous == index else read_frame(previous).frame_bgr
        if image is not None and image.shape == frame.shape:
            references.append(image)
        on_progress(20 + 30 * loaded // len(previous_indices))
    if len(references) == 3:
        first, second, third = references
        low, high = cv2.min(first, second), cv2.max(first, second)
        background = cv2.max(low, cv2.min(high, third))
    elif len(references) == 2:
        background = (np.add(*references, dtype=np.uint16) // 2).astype(np.uint8)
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
            return None
        calibration = create_projection_calibration(board, line, (width, height), camera_signature)
    return prepare_board_evidence_renderer(
        (width, height), calibration, band, (), background=background,
        show_foul_line=show_foul_line,
    )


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
    frame_cache: ProjectionFrameCache | None = None,
    stop_requested: Callable[[], bool] = lambda: False,
    show_foul_line: bool = True,
) -> ProjectionPreview:
    frames = frame_cache if frame_cache is not None else ProjectionFrameCache()
    media = read_frame(frame_index)
    source, index, timestamp = media.frame_bgr, media.frame_index, media.timestamp_ns
    if source is None:
        return ProjectionPreview(index, timestamp, message_key="projection.no_decodable")
    on_progress(20)
    if frames.renderer is None:
        reference = index if reference_frame_index is None else reference_frame_index
        frames.renderer = _projection_renderer(read_frame, media, reference, fps, roi,
                                               stored, camera_signature, foul_area, on_progress,
                                               show_foul_line)
        frames.frame_shape = source.shape
        if frames.renderer is None:
            return ProjectionPreview(index, timestamp, message_key="projection.preview_needs_calibration")
    anchor = frames.project(read_frame, index, media)
    if anchor is None:
        return ProjectionPreview(index, timestamp, message_key="projection.no_decodable")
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
            if stop_requested():
                break
            projected = frames.project(read_frame, position)
            if projected is not None:
                motion.append(projected)
            on_progress(80 + 20 * done // len(indices))
    else:
        on_progress(100)
    return ProjectionPreview(index, anchor.timestamp_ns, anchor.image, motion=tuple(motion))
