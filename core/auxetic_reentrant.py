from __future__ import annotations

import numpy as np


DEFAULT_REENTRANT_ANGLE_DEG = 60.0
MIN_REENTRANT_ANGLE_DEG = 50.0
MAX_REENTRANT_ANGLE_DEG = 75.0
_PERIOD = 2.0 * np.pi
_HALF_PERIOD = np.pi


def reentrant_honeycomb_field(
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
    angle_deg: float = DEFAULT_REENTRANT_ANGLE_DEG,
) -> np.ndarray:
    """Return distance to a periodic extruded re-entrant honeycomb skeleton."""
    del z_grid
    angle = _validated_angle(angle_deg)
    x_cell = np.mod(x_grid, _PERIOD)
    y_cell = np.mod(y_grid, _PERIOD)
    offset = _HALF_PERIOD * np.tan(np.deg2rad(90.0 - angle))
    field = _vertical_rib_distance(x_cell, y_cell, offset)
    for start, end in _inclined_ribs(offset):
        field = np.minimum(field, _periodic_segment_distance(x_cell, y_cell, start, end))
    return field.astype(np.float32, copy=False)


def _validated_angle(angle_deg: float) -> float:
    return float(np.clip(angle_deg, MIN_REENTRANT_ANGLE_DEG, MAX_REENTRANT_ANGLE_DEG))


def _vertical_rib_distance(x: np.ndarray, y: np.ndarray, offset: float) -> np.ndarray:
    start = (0.0, _HALF_PERIOD - offset)
    end = (0.0, _HALF_PERIOD + offset)
    return _periodic_segment_distance(x, y, start, end)


def _inclined_ribs(offset: float) -> tuple[tuple[tuple[float, float], tuple[float, float]], ...]:
    lower = _HALF_PERIOD - offset
    upper = _HALF_PERIOD + offset
    center = (_HALF_PERIOD, _HALF_PERIOD)
    return (((0.0, lower), center), ((0.0, upper), center), (center, (_PERIOD, lower)), (center, (_PERIOD, upper)))


def _periodic_segment_distance(
    x: np.ndarray,
    y: np.ndarray,
    start: tuple[float, float],
    end: tuple[float, float],
) -> np.ndarray:
    distances = [_segment_distance(x + dx, y + dy, start, end) for dx in (-_PERIOD, 0.0, _PERIOD) for dy in (-_PERIOD, 0.0, _PERIOD)]
    return np.minimum.reduce(distances)


def _segment_distance(
    x: np.ndarray,
    y: np.ndarray,
    start: tuple[float, float],
    end: tuple[float, float],
) -> np.ndarray:
    vx, vy = end[0] - start[0], end[1] - start[1]
    projection = np.clip(((x - start[0]) * vx + (y - start[1]) * vy) / (vx * vx + vy * vy), 0.0, 1.0)
    return np.hypot(x - (start[0] + projection * vx), y - (start[1] + projection * vy))

