from __future__ import annotations

from itertools import product
from typing import Any

import numpy as np

from services.weierstrass_repeat_constants import DEFAULT_REPEAT_COUNT, REPEAT_COUNT_KEYS


def repeat_counts(values: dict[str, Any]) -> tuple[int, int, int]:
    """Return normalized Weierstrass module counts for X, Y and Z."""
    return tuple(max(int(values.get(key, DEFAULT_REPEAT_COUNT)), DEFAULT_REPEAT_COUNT) for key in REPEAT_COUNT_KEYS)


def repeated_local_coordinates(
    grids: tuple[np.ndarray, np.ndarray, np.ndarray],
    lengths: tuple[float, float, float],
    counts: tuple[int, int, int],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Map global coordinates into the centered coordinate system of each repeated module."""
    return tuple(_local_coordinate(grid, length, count) for grid, length, count in zip(grids, lengths, counts))


def repeated_surface_points(
    points: np.ndarray,
    bounds: tuple[tuple[float, float], tuple[float, float], tuple[float, float]],
    counts: tuple[int, int, int],
) -> np.ndarray:
    """Copy centered surface points to every requested module center."""
    centers = [_axis_centers(start, end, count) for (start, end), count in zip(bounds, counts)]
    offsets = np.asarray(list(product(*centers)), dtype=np.float64)
    return (points[None, :, :] + offsets[:, None, :]).reshape(-1, 3)


def _local_coordinate(grid: np.ndarray, length: float, count: int) -> np.ndarray:
    if int(count) == DEFAULT_REPEAT_COUNT:
        return grid - float(length) / 2.0
    span = max(float(length) / max(int(count), 1), np.finfo(float).eps)
    return np.mod(grid, span) - span / 2.0


def _axis_centers(start: float, end: float, count: int) -> np.ndarray:
    span = (float(end) - float(start)) / max(int(count), 1)
    return float(start) + span * (np.arange(max(int(count), 1)) + 0.5)
