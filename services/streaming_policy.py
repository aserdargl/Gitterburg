"""Automatic selection policy for memory-bounded model generation."""

from math import ceil, prod
from typing import Any

from services.mesh_spacing import normalized_mesh_spacing
from services.result import Result
from services.streaming_safety_constants import FULL_GRID_FALLBACK_ERROR


def full_grid_memory_point_limit() -> int:
    """Normal Mode uses the full-grid RAM budget, not a streamed block limit."""
    from services.performance_constants import GENERATION_BYTES_PER_VOXEL_ESTIMATE, MEMORY_RESERVE_BYTES
    from services.performance_runtime import current_performance_settings
    from services.system_resources import current_system_resources

    settings = current_performance_settings()
    resources = current_system_resources()
    usable = max(0, resources.available_memory_bytes - MEMORY_RESERVE_BYTES)
    return min(settings.cache_byte_limit, usable) // GENERATION_BYTES_PER_VOXEL_ESTIMATE


def validate_full_grid_fallback(
    values: dict[str, Any], spacing_mm: float | None,
    point_budget: int | None, target_voxels: int,
) -> Result[None]:
    """Reject an oversized unbounded fallback before allocating grid arrays."""
    if spacing_mm is None:
        return Result.ok(None)
    points = estimated_grid_points(values, spacing_mm)
    effective_points = min(points, point_budget) if point_budget else points
    if effective_points > target_voxels:
        return Result.fail(FULL_GRID_FALLBACK_ERROR)
    return Result.ok(None)


def estimated_grid_points(values: dict[str, Any], spacing_mm: float | None) -> int:
    """Estimate structured-grid points from dimensions and mesh spacing."""
    spacing = float(spacing_mm) if spacing_mm is not None else normalized_mesh_spacing(values["mesh"])
    dimensions = (values["length"], values["width"], values["height"])
    return prod(max(int(ceil(float(length) / spacing)) + 1, 2) for length in dimensions)


def requires_streaming(values: dict[str, Any], spacing_mm: float | None, point_limit: int) -> bool:
    """Return whether the estimated full grid exceeds the safe in-memory limit."""
    return estimated_grid_points(values, spacing_mm) > int(point_limit)


def streamed_partition_fits(
    values: dict[str, Any], spacing_mm: float, target_voxels: int,
) -> bool:
    """Every finite positive resolution can be partitioned lazily."""
    return True
