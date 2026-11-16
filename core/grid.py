from __future__ import annotations

import logging

from typing import Sequence, Union

import numpy as np
from scipy.integrate import cumulative_trapezoid

from core.rust_backend import RustGridBackend
from core.acceleration_settings import current_acceleration_settings


logger = logging.getLogger(__name__)

# ── Grid result cache ──────────────────────────────────────────────────────────
# Grid construction is pure (same inputs → same outputs) and can be expensive
# for large point counts.  A small dict cache avoids redundant work when the
# user triggers multiple fast previews without changing grid parameters.
_GRID_CACHE: dict = {}
_GRADED_GRID_CACHE: dict = {}
_GRID_CACHE_MAX = 6  # cap keeps memory bounded; LRU-style (FIFO eviction)
_RUST_GRID_BACKEND = RustGridBackend()


def trim_grid_caches(max_bytes: int) -> None:
    """Evict oldest cached grids until their retained arrays fit *max_bytes*."""
    limit = max(0, int(max_bytes))
    for cache in (_GRID_CACHE, _GRADED_GRID_CACHE):
        _trim_cache_bytes(cache, limit)


def _trim_cache_bytes(cache: dict, limit: int) -> None:
    while cache and _cache_nbytes(cache) > limit:
        del cache[next(iter(cache))]


def _cache_nbytes(cache: dict) -> int:
    arrays = (item for result in cache.values() for item in result if isinstance(item, np.ndarray))
    return sum(int(array.nbytes) for array in arrays)


def _evict_if_full(cache: dict) -> None:
    """Remove the oldest entry when the cache is at capacity."""
    if len(cache) >= _GRID_CACHE_MAX:
        try:
            del cache[next(iter(cache))]
        except StopIteration:
            logger.debug('Cache may already be empty during eviction', exc_info=True)


def _uniform_key(
    cell_size: np.ndarray,
    dims: np.ndarray,
    mesh_pts: int,
    boundary_type: str,
    radius_value: float,
    max_total_points: int | None,
    target_spacing_mm: float | None,
) -> tuple:
    return (
        tuple(float(v) for v in cell_size),
        tuple(float(v) for v in dims),
        int(mesh_pts),
        str(boundary_type),
        float(radius_value),
        max_total_points,
        None if target_spacing_mm is None else float(target_spacing_mm),
    )


def _graded_key(
    cell_start: np.ndarray,
    cell_end: np.ndarray,
    lengths: np.ndarray,
    mesh_pts: int,
    boundary_type: str,
    radius_value: float,
    max_total_points: int | None,
    target_spacing_mm: float | None,
) -> tuple:
    return (
        tuple(float(v) for v in cell_start),
        tuple(float(v) for v in cell_end),
        tuple(float(v) for v in lengths),
        int(mesh_pts),
        str(boundary_type),
        float(radius_value),
        max_total_points,
        None if target_spacing_mm is None else float(target_spacing_mm),
    )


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


def _uniform_point_counts(
    cell_size: np.ndarray,
    dims: np.ndarray,
    mesh_pts: int,
    target_spacing_mm: float | None,
) -> np.ndarray:
    if target_spacing_mm is None:
        return np.maximum(np.round(mesh_pts * dims), 8).astype(int)
    lengths = np.maximum(cell_size * dims, 0.0)
    spacing = max(float(target_spacing_mm), 1e-9)
    return np.maximum(np.round(lengths / spacing), 8).astype(int)


def _graded_point_counts(
    lengths: np.ndarray,
    dims: np.ndarray,
    mesh_pts: int,
    target_spacing_mm: float | None,
) -> np.ndarray:
    if target_spacing_mm is None:
        return np.maximum(np.round(mesh_pts * dims), 8).astype(int)
    spacing = max(float(target_spacing_mm), 1e-9)
    return np.maximum(np.round(np.maximum(lengths, 0.0) / spacing), 8).astype(int)


def get_boundary(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: np.ndarray,
    boundary_type: str,
    radius_value: float,
) -> np.ndarray:
    """Return a signed-distance field: ≤ 0 is inside the boundary shape."""
    rust_field = _build_rust_boundary_field(real_x, real_y, real_z, lengths, boundary_type, radius_value)
    if rust_field is not None:
        return rust_field
    return _get_boundary_numpy(real_x, real_y, real_z, lengths, boundary_type, radius_value)


def _build_rust_boundary_field(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: np.ndarray,
    boundary_type: str,
    radius_value: float,
) -> np.ndarray | None:
    if not current_acceleration_settings().rust_enabled:
        return None
    builder = getattr(_RUST_GRID_BACKEND, "build_boundary_field", None)
    if builder is None:
        return None
    return builder(real_x, real_y, real_z, lengths, boundary_type, radius_value)


def _get_boundary_numpy(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: np.ndarray,
    boundary_type: str,
    radius_value: float,
) -> np.ndarray:
    cx = np.float32(lengths[0] / 2.0)
    cy = np.float32(lengths[1] / 2.0)
    cz = np.float32(lengths[2] / 2.0)

    if boundary_type == "Cylindrical":
        r = np.float32(float(radius_value) if float(radius_value) > 0 else min(lengths[0], lengths[1]) / 2)
        return (np.sqrt((real_x - cx) ** 2 + (real_y - cy) ** 2) - r).astype(np.float32, copy=False)

    if boundary_type == "Spherical":
        r = np.float32(float(radius_value) if float(radius_value) > 0 else min(lengths) / 2)
        return (np.sqrt((real_x - cx) ** 2 + (real_y - cy) ** 2 + (real_z - cz) ** 2) - r).astype(np.float32, copy=False)

    return -np.ones_like(real_x, dtype=np.float32)


def _build_uniform_arrays(
    cell_size: np.ndarray,
    dims: np.ndarray,
    point_counts: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    if not current_acceleration_settings().rust_enabled:
        return _build_numpy_uniform_arrays(cell_size, dims, point_counts)
    rust_arrays = _RUST_GRID_BACKEND.build_uniform_grid(cell_size, dims, point_counts)
    if rust_arrays is not None:
        return rust_arrays[:6]
    return _build_numpy_uniform_arrays(cell_size, dims, point_counts)


def _build_numpy_uniform_arrays(
    cell_size: np.ndarray,
    dims: np.ndarray,
    point_counts: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    x_mm, y_mm, z_mm = uniform_axes_mm(cell_size, dims, point_counts)
    return _meshgrid_from_axes(cell_size, x_mm, y_mm, z_mm)


def uniform_axes_mm(
    cell_size: np.ndarray,
    dims: np.ndarray,
    point_counts: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return the 1-D mm-space axes of a uniform grid (separable coordinates).

    The full meshgrid is the outer product of these axes, so a z-slab grid can
    be rebuilt by meshgridding ``x_mm``, ``y_mm`` and a *slice* of ``z_mm`` —
    yielding coordinates bit-identical to slicing the full grid, without ever
    materialising the full N³ coordinate arrays.
    """
    lengths = cell_size * dims
    x_mm = np.linspace(0, lengths[0], int(point_counts[0]), dtype=np.float32)
    y_mm = np.linspace(0, lengths[1], int(point_counts[1]), dtype=np.float32)
    z_mm = np.linspace(0, lengths[2], int(point_counts[2]), dtype=np.float32)
    return x_mm, y_mm, z_mm


def uniform_point_counts(
    cell_size: np.ndarray,
    dims: np.ndarray,
    mesh_pts: int,
    target_spacing_mm: float | None,
    max_total_points: int | None,
) -> np.ndarray:
    """Resolve uniform grid point counts, honouring an optional budget cap."""
    counts = _uniform_point_counts(cell_size, dims, mesh_pts, target_spacing_mm)
    return _limit_point_counts(counts, max_total_points)


def _meshgrid_from_axes(
    cell_size: np.ndarray,
    x_mm: np.ndarray,
    y_mm: np.ndarray,
    z_mm: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    x_phase = (2 * np.pi * x_mm / cell_size[0]).astype(np.float32)
    y_phase = (2 * np.pi * y_mm / cell_size[1]).astype(np.float32)
    z_phase = (2 * np.pi * z_mm / cell_size[2]).astype(np.float32)
    x_grid, y_grid, z_grid = np.meshgrid(x_phase, y_phase, z_phase, indexing="ij")
    real_x, real_y, real_z = np.meshgrid(x_mm, y_mm, z_mm, indexing="ij")
    return x_grid, y_grid, z_grid, real_x, real_y, real_z


def build_grid(
    cell_size: Union[float, np.ndarray],
    dims: Union[Sequence[float], np.ndarray],
    mesh_pts: int,
    boundary_type: str = "Cuboid",
    radius_value: float = 1,
    max_total_points: int | None = None,
    target_spacing_mm: float | None = None,
) -> GridResult:
    """Build a uniform phase-space grid with *mesh_pts* points per cell per axis.

    Results are cached by input parameters.  Identical calls (e.g. repeated
    live-preview triggers with unchanged geometry settings) return the cached
    grid without recomputation.
    """
    from core.tiled_generation_context import tiled_generation_state

    tiled = tiled_generation_state()
    if tiled is not None:
        return tiled.grid(cell_size, dims, mesh_pts, boundary_type, radius_value,
                          max_total_points, target_spacing_mm)
    cell_size = _coerce_cell_size(cell_size)
    dims = np.array(dims, dtype=float)

    key = _uniform_key(cell_size, dims, mesh_pts, boundary_type, radius_value, max_total_points, target_spacing_mm)
    if key in _GRID_CACHE:
        return _GRID_CACHE[key]

    point_counts = _uniform_point_counts(cell_size, dims, mesh_pts, target_spacing_mm)
    point_counts = _limit_point_counts(point_counts, max_total_points)

    x_grid, y_grid, z_grid, real_x, real_y, real_z = _build_uniform_arrays(cell_size, dims, point_counts)
    lengths = cell_size * dims
    boundary_field = get_boundary(real_x, real_y, real_z, lengths, boundary_type, radius_value)
    mask = boundary_field <= 0
    result: GridResult = (x_grid, y_grid, z_grid, real_x, real_y, real_z, mask, boundary_field, point_counts)

    _evict_if_full(_GRID_CACHE)
    _GRID_CACHE[key] = result
    return result


def build_graded_grid(
    cell_start: Union[float, np.ndarray],
    cell_end: Union[float, np.ndarray],
    lengths: Union[list[float], np.ndarray],
    mesh_pts: int,
    boundary_type: str = "Cuboid",
    radius_value: float = 1,
    max_total_points: int | None = None,
    target_spacing_mm: float | None = None,
    cell_middle: np.ndarray | None = None,
) -> GridResult:
    """Build a graded-cell grid with an optional cell size at the axis midpoint.

    Phase accumulation is computed via cumulative trapezoidal integration so
    that the spatial frequency matches the local cell size at every point.
    Results are cached by input parameters.
    """
    from core.tiled_generation_context import tiled_generation_state

    tiled = tiled_generation_state()
    if tiled is not None:
        return tiled.graded_grid(cell_start, cell_end, lengths, mesh_pts, boundary_type,
                                 radius_value, max_total_points, target_spacing_mm, cell_middle)
    lengths = np.array(lengths, dtype=float)
    cell_start = _coerce_cell_size(cell_start)
    cell_end = _coerce_cell_size(cell_end)

    key = _graded_key(cell_start, cell_end, lengths, mesh_pts, boundary_type, radius_value, max_total_points, target_spacing_mm)
    if cell_middle is not None:
        cell_middle = _coerce_cell_size(cell_middle)
        key += (tuple(float(v) for v in cell_middle),)
    if key in _GRADED_GRID_CACHE:
        return _GRADED_GRID_CACHE[key]
    avg_cell = (cell_start + cell_end) / 2.0
    if cell_middle is not None:
        avg_cell = (cell_start + 2.0 * cell_middle + cell_end) / 4.0
    dims = lengths / np.maximum(avg_cell, 1e-9)
    point_counts = _graded_point_counts(lengths, dims, mesh_pts, target_spacing_mm)
    point_counts = _limit_point_counts(point_counts, max_total_points)

    def _calc_phase(start: float, end: float, length: float, points: int, middle: float | None) -> tuple[np.ndarray, np.ndarray]:
        axis_mm = np.linspace(0, length, points, dtype=np.float32)
        local_size = interpolate_cell_size(axis_mm / max(length, 1e-9), start, end, middle)
        phase = cumulative_trapezoid(2 * np.pi / local_size, x=axis_mm, initial=0).astype(np.float32)
        return phase, axis_mm

    x_phase, x_mm = _calc_phase(cell_start[0], cell_end[0], lengths[0], point_counts[0], None if cell_middle is None else cell_middle[0])
    y_phase, y_mm = _calc_phase(cell_start[1], cell_end[1], lengths[1], point_counts[1], None if cell_middle is None else cell_middle[1])
    z_phase, z_mm = _calc_phase(cell_start[2], cell_end[2], lengths[2], point_counts[2], None if cell_middle is None else cell_middle[2])

    x_grid, y_grid, z_grid = np.meshgrid(x_phase, y_phase, z_phase, indexing="ij")
    real_x, real_y, real_z = np.meshgrid(x_mm, y_mm, z_mm, indexing="ij")

    boundary_field = get_boundary(real_x, real_y, real_z, lengths, boundary_type, radius_value)
    mask = boundary_field <= 0
    result: GridResult = (x_grid, y_grid, z_grid, real_x, real_y, real_z, mask, boundary_field, point_counts)

    _evict_if_full(_GRADED_GRID_CACHE)
    _GRADED_GRID_CACHE[key] = result
    return result


def interpolate_cell_size(coordinate, start: float, end: float, middle: float | None = None):
    """Interpolate pitch, preserving the legacy linear profile when middle is absent."""
    if middle is None:
        return start + (end - start) * coordinate
    return np.where(
        coordinate <= 0.5,
        start + (middle - start) * coordinate * 2.0,
        middle + (end - middle) * (coordinate - 0.5) * 2.0,
    )
