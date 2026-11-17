"""Image loading and smoothing for texture height maps."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


def load_height_map(path: str, smoothing: float = 0.0) -> np.ndarray:
    """Load one cached grayscale height map keyed by file revision and blur."""
    resolved = Path(path).resolve()
    return _cached_height_map(str(resolved), resolved.stat().st_mtime_ns, round(float(smoothing), 3))


@lru_cache(maxsize=16)
def _cached_height_map(path: str, _modified_ns: int, smoothing: float) -> np.ndarray:
    with Image.open(path) as source:
        image = source.convert("L")
    if smoothing > 0.0:
        image = image.filter(ImageFilter.GaussianBlur(radius=smoothing))
    height_map = np.asarray(image, dtype=float) / 255.0
    height_map.setflags(write=False)
    return height_map


def clear_height_map_cache() -> None:
    """Clear cached custom maps after an explicit texture source reset."""
    _cached_height_map.cache_clear()


def sample_height_map(
    u_values: np.ndarray,
    v_values: np.ndarray,
    height_map: np.ndarray,
) -> np.ndarray:
    """Sample a repeating height map using bilinear interpolation."""
    height, width = height_map.shape
    # Texel centers and wrapped neighbors keep both repeat seams continuous.
    x_values = np.mod(u_values, 1.0) * width - 0.5
    y_values = (1.0 - np.mod(v_values, 1.0)) * height - 0.5
    floor_x, floor_y = np.floor(x_values).astype(int), np.floor(y_values).astype(int)
    dx, dy = x_values - floor_x, y_values - floor_y
    x0, y0 = floor_x % width, floor_y % height
    x1, y1 = (floor_x + 1) % width, (floor_y + 1) % height
    top = height_map[y0, x0] * (1.0 - dx) + height_map[y0, x1] * dx
    bottom = height_map[y1, x0] * (1.0 - dx) + height_map[y1, x1] * dx
    return top * (1.0 - dy) + bottom * dy
