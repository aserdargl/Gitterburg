from __future__ import annotations

from typing import Union

import numpy as np
from scipy.integrate import cumulative_trapezoid

# Return type shared by build_grid and build_graded_grid.
GridResult = tuple[
    np.ndarray,  # x_grid  (phase space)
    np.ndarray,  # y_grid
    np.ndarray,  # z_grid
    np.ndarray,  # real_x  (mm)
    np.ndarray,  # real_y
    np.ndarray,  # real_z
    np.ndarray,  # mask    (bool)
    np.ndarray,  # boundary_field
    np.ndarray,  # point_counts (int)
]


def _coerce_cell_size(cell_size: Union[float, np.ndarray]) -> np.ndarray:
    if np.isscalar(cell_size):
        return np.array([cell_size, cell_size, cell_size], dtype=float)
    return np.array(cell_size, dtype=float)


def _limit_point_counts(point_counts: np.ndarray, max_total_points: int | None) -> np.ndarray:
    point_counts = np.maximum(np.array(point_counts, dtype=int), 8)
    if max_total_points is None or int(np.prod(point_counts, dtype=np.int64)) <= max_total_points:
        return point_counts

    scale = (max_total_points / max(int(np.prod(point_counts, dtype=np.int64)), 1)) ** (1.0 / 3.0)
    limited = np.maximum(np.floor(point_counts * scale).astype(int), 8)

    while int(np.prod(limited, dtype=np.int64)) > max_total_points:
        axis = int(np.argmax(limited))
        if limited[axis] <= 8:
            break
        limited[axis] -= 1
    return limited


def get_boundary(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: np.ndarray,
    boundary_type: str,
    radius_value: float,
) -> np.ndarray:
    """Return a signed-distance field: ≤ 0 is inside the boundary shape."""
    cx, cy, cz = lengths / 2.0

    if boundary_type == "Cylindrical":
        r = float(radius_value) if float(radius_value) > 0 else min(lengths[0], lengths[1]) / 2
        return np.sqrt((real_x - cx) ** 2 + (real_y - cy) ** 2) - r

    if boundary_type == "Spherical":
        r = float(radius_value) if float(radius_value) > 0 else min(lengths) / 2
        return np.sqrt((real_x - cx) ** 2 + (real_y - cy) ** 2 + (real_z - cz) ** 2) - r

    return -np.ones_like(real_x)


def build_grid(
    cell_size: Union[float, np.ndarray],
    dims: Union[list[int], np.ndarray],
    mesh_pts: int,
    boundary_type: str = "Cuboid",
    radius_value: float = 1,
    max_total_points: int | None = None,
) -> GridResult:
    """Build a uniform phase-space grid with *mesh_pts* points per cell per axis."""
    cell_size = _coerce_cell_size(cell_size)
    dims = np.array(dims, dtype=float)
    lengths = cell_size * dims
    point_counts = np.maximum(np.round(mesh_pts * dims), 8).astype(int)
    point_counts = _limit_point_counts(point_counts, max_total_points)

    x_mm = np.linspace(0, lengths[0], point_counts[0], dtype=np.float32)
    y_mm = np.linspace(0, lengths[1], point_counts[1], dtype=np.float32)
    z_mm = np.linspace(0, lengths[2], point_counts[2], dtype=np.float32)

    x_phase = (2 * np.pi * x_mm / cell_size[0]).astype(np.float32)
    y_phase = (2 * np.pi * y_mm / cell_size[1]).astype(np.float32)
    z_phase = (2 * np.pi * z_mm / cell_size[2]).astype(np.float32)

    x_grid, y_grid, z_grid = np.meshgrid(x_phase, y_phase, z_phase, indexing="ij")
    real_x, real_y, real_z = np.meshgrid(x_mm, y_mm, z_mm, indexing="ij")

    boundary_field = get_boundary(real_x, real_y, real_z, lengths, boundary_type, radius_value)
    mask = boundary_field <= 0
    return x_grid, y_grid, z_grid, real_x, real_y, real_z, mask, boundary_field, point_counts


def build_graded_grid(
    cell_start: Union[float, np.ndarray],
    cell_end: Union[float, np.ndarray],
    lengths: Union[list[float], np.ndarray],
    mesh_pts: int,
    boundary_type: str = "Cuboid",
    radius_value: float = 1,
    max_total_points: int | None = None,
) -> GridResult:
    """Build a graded-cell grid where cell size varies linearly from *cell_start* to *cell_end*.

    Phase accumulation is computed via cumulative trapezoidal integration so
    that the spatial frequency matches the local cell size at every point.
    """
    lengths = np.array(lengths, dtype=float)
    cell_start = _coerce_cell_size(cell_start)
    cell_end = _coerce_cell_size(cell_end)
    avg_cell = (cell_start + cell_end) / 2.0
    dims = lengths / np.maximum(avg_cell, 1e-9)
    point_counts = np.maximum(np.round(mesh_pts * dims), 8).astype(int)
    point_counts = _limit_point_counts(point_counts, max_total_points)

    def _calc_phase(start: float, end: float, length: float, points: int) -> tuple[np.ndarray, np.ndarray]:
        axis_mm = np.linspace(0, length, points, dtype=np.float32)
        local_size = start + (end - start) * (axis_mm / max(length, 1e-9))
        phase = cumulative_trapezoid(2 * np.pi / local_size, x=axis_mm, initial=0).astype(np.float32)
        return phase, axis_mm

    x_phase, x_mm = _calc_phase(cell_start[0], cell_end[0], lengths[0], point_counts[0])
    y_phase, y_mm = _calc_phase(cell_start[1], cell_end[1], lengths[1], point_counts[1])
    z_phase, z_mm = _calc_phase(cell_start[2], cell_end[2], lengths[2], point_counts[2])

    x_grid, y_grid, z_grid = np.meshgrid(x_phase, y_phase, z_phase, indexing="ij")
    real_x, real_y, real_z = np.meshgrid(x_mm, y_mm, z_mm, indexing="ij")

    boundary_field = get_boundary(real_x, real_y, real_z, lengths, boundary_type, radius_value)
    mask = boundary_field <= 0
    return x_grid, y_grid, z_grid, real_x, real_y, real_z, mask, boundary_field, point_counts
