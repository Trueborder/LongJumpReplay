from __future__ import annotations

from typing import Sequence

import cv2
import numpy as np


def _fit_edge(axis: np.ndarray, edge: np.ndarray, length: int) -> np.ndarray | None:
    """Fit a shallow curve without letting isolated damage choose the edge."""
    position = axis / max(1, length - 1)
    if len(position) < 12 or np.ptp(position) < .24:
        return None
    keep = np.ones(len(position), dtype=bool)
    for _ in range(3):
        if keep.sum() < max(12, len(position) * .65):
            return None
        curve = np.polyfit(position[keep], edge[keep], 2)
        residual = np.abs(np.polyval(curve, position) - edge)
        keep = residual <= max(2.0, float(np.median(residual)) * 3)
    if keep.sum() < max(12, len(position) * .65):
        return None
    return curve


def detect_partial_board(
    frame: np.ndarray, roi: Sequence[float] | None = None,
) -> tuple[np.ndarray, np.ndarray] | None:
    """Trace the visible white board and adjoining dark strip at an image edge."""
    if frame is None or frame.ndim != 3 or min(frame.shape[:2]) < 32:
        return None
    scale = min(1.0, 960 / max(frame.shape[:2]))
    small = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else frame
    b, g, r = (channel.astype(np.int16) for channel in cv2.split(small))
    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    light = ((gray > 135) & (r <= np.minimum(b, g) + 22)).astype(np.uint8)
    light = cv2.morphologyEx(light, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    light = cv2.morphologyEx(light, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    _, labels, stats, _ = cv2.connectedComponentsWithStats(light)
    height, width = light.shape
    best: tuple[float, np.ndarray, np.ndarray] | None = None
    for label, (x, y, w, h, area) in enumerate(stats[1:], 1):
        if not .008 * light.size <= area <= .69 * light.size or min(w, h) < 14:
            continue
        if roi is not None and len(roi) == 4:
            rx, ry, rw, rh = roi
            intersection = max(0, min(x + w, (rx + rw) * width) - max(x, rx * width))
            intersection *= max(0, min(y + h, (ry + rh) * height) - max(y, ry * height))
            if intersection < w * h * .14:
                continue
        component = labels == label
        for transposed in (False, True):
            mask = component.T if transposed else component
            values = gray.T if transposed else gray
            axis_len, cross_len = mask.shape
            span = np.flatnonzero(np.count_nonzero(mask, axis=1) >= max(10, cross_len * .02))
            if len(span) < axis_len * .28:
                continue
            start, end = int(span[0]), int(span[-1])
            if min(start, axis_len - 1 - end) > max(4, axis_len * .035):
                continue
            samples = span[3:-3:max(1, len(span) // 95)]
            low, high = [], []
            for row in samples:
                occupied = np.flatnonzero(mask[row])
                low.append(occupied[0])
                high.append(occupied[-1])
            low, high = np.asarray(low), np.asarray(high)
            if np.median(high - low) > (end - start) * .82:
                continue
            low_fit = _fit_edge(samples, low, axis_len)
            high_fit = _fit_edge(samples, high, axis_len)
            if low_fit is None or high_fit is None:
                continue
            ends = np.asarray((start, end)) / (axis_len - 1)
            board = np.column_stack((
                np.concatenate((np.polyval(low_fit, ends), np.polyval(high_fit, ends)[::-1])),
                (start, end, end, start),
            ))
            for side, sign, near_fit in ((low, -1, low_fit), (high, 1, high_fit)):
                outer_axis, outer_edge = [], []
                supporting = 0
                for row, edge, board_width in zip(samples, side, high - low):
                    inner = edge - sign * np.arange(4, 9)
                    outer = edge + sign * np.arange(4, min(max(12, int(board_width * 1.3)), cross_len // 3))
                    outer = outer[(outer >= 0) & (outer < cross_len)]
                    if len(outer) < 8 or inner.min() < 0 or inner.max() >= cross_len:
                        continue
                    level = float(np.median(values[row, inner]))
                    profile = values[row, outer]
                    if np.median(profile[:6]) > level - 36:
                        continue
                    supporting += 1
                    bright = profile >= level - 28
                    exits = np.flatnonzero(np.convolve(bright, np.ones(5, np.uint8), mode="valid") == 5)
                    if len(exits) and exits[0] >= 3:
                        outer_axis.append(row)
                        outer_edge.append(outer[exits[0]] - sign)
                support = supporting / len(samples)
                far_fit = _fit_edge(np.asarray(outer_axis), np.asarray(outer_edge), axis_len)
                if support < .62 or far_fit is None:
                    continue
                near = np.polyval(near_fit, ends) + sign * .5
                far = np.polyval(far_fit, ends)
                if np.any((far - near) * sign < 5):
                    continue
                strip = np.column_stack(((*near, *far[::-1]), (start, end, end, start)))
                limit = np.asarray((cross_len - 1, axis_len - 1))
                board_result = np.clip(board, 0, limit)
                strip = np.clip(strip, 0, limit)
                score = support * np.sqrt(area) * min(1, len(outer_axis) / (len(samples) * .65))
                if best is None or score > best[0]:
                    best = (score, board_result[:, ::-1] if transposed else board_result,
                            strip[:, ::-1] if transposed else strip)
    if best is None:
        return None
    return (best[1] / scale).astype(np.float32), (best[2] / scale).astype(np.float32)


def curved_foul_outline(
    background: np.ndarray, foul_polygon: np.ndarray, line: np.ndarray,
) -> np.ndarray:
    """Follow a continuously visible curved edge close to the confirmed line."""
    vertices = cv2.convexHull(foul_polygon.astype(np.float32)).reshape(-1, 2)
    direction = line[1] - line[0]
    length = float(np.linalg.norm(direction))
    if length < 25:
        return vertices
    tangent = direction / length
    normal = np.asarray((-tangent[1], tangent[0]), np.float32)
    normal *= np.sign((vertices.mean(axis=0) - line[0]) @ normal)
    radius = min(20, max(4, round(length * .065)))
    gray = cv2.GaussianBlur(cv2.cvtColor(background, cv2.COLOR_BGR2GRAY), (3, 3), 0)
    positions = np.arange(1, round(length) - 1, max(1, round(length / 125)))
    offsets = np.arange(-radius, radius + 1)
    grid = line[0] + positions[:, None, None] * tangent + offsets[None, :, None] * normal
    sampled = cv2.remap(gray, grid[:, :, 0].astype(np.float32), grid[:, :, 1].astype(np.float32),
                        cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
    gradient = sampled[:, :-4] - sampled[:, 4:]
    indices = gradient.argmax(axis=1)
    supported = gradient[np.arange(len(indices)), indices] >= 24
    if supported.mean() < .72:
        return vertices
    measured = offsets[indices + 2]
    curve = _fit_edge(positions[supported], measured[supported], round(length) + 1)
    if curve is None:
        return vertices
    ends = np.polyval(curve, (0.0, 1.0))
    if np.max(np.abs(ends)) > max(3.0, radius * .40):
        return vertices
    t = np.linspace(0, 1, 33)
    fitted = np.polyval(curve, t)
    # Keep manual endpoints. Correct the bowed part only when the image
    # consistently supports it. A flat edge preserves the confirmed geometry.
    displacement = fitted - np.interp(t, (0, 1), ends)
    if np.max(np.abs(displacement)) < 1.5:
        return vertices
    side = (vertices - line[0]) @ normal
    far = vertices[np.argsort(side)[-2:]]
    far = far[np.argsort((far - line[0]) @ tangent)]
    near = line[0] + t[:, None] * direction + displacement[:, None] * normal
    return np.vstack((near, far[::-1]))


def curved_foul_mask(background: np.ndarray, foul_polygon: np.ndarray, line: np.ndarray) -> np.ndarray:
    mask = np.zeros(background.shape[:2], np.uint8)
    outline = np.rint(curved_foul_outline(background, foul_polygon, line)).astype(np.int32)
    if len(outline) == 4:
        cv2.fillConvexPoly(mask, outline, 1)
    else:
        cv2.fillPoly(mask, [outline], 1)
    return mask
