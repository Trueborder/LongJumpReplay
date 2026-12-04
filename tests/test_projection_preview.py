import numpy as np

from src.models import MediaFrame
from src.projection_preview import ProjectionFrameCache, projection_neighbours


def test_projection_prefetch_window_and_cache_eviction(monkeypatch):
    assert projection_neighbours(10, 26, 25) == (11, 9, 12, 8, 13, 7, 14, 6, 15, 5)
    assert max(projection_neighbours(45, 80, 120)) == 69
    assert projection_neighbours(1, 4, 25) == (2, 0, 3)

    monkeypatch.setattr("src.projection_preview.PROJECTION_CACHE_BYTES", 24)
    cache = ProjectionFrameCache()
    cache.frame_shape = (2, 2, 3)
    cache.renderer = lambda image: image.copy()
    reads = []

    def read(index):
        reads.append(index)
        return MediaFrame(np.zeros((2, 2, 3), dtype=np.uint8), index * 100, index, 20, 25)

    first = cache.project(read, 4)
    cache.project(read, 5)
    assert cache.project(read, 4) is first
    cache.project(read, 6)
    assert cache.missing((4, 5, 6)) == (5,)
    assert reads == [4, 5, 6]
