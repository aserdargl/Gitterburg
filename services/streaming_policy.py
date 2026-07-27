"""Automatic selection policy for memory-bounded model generation."""

from math import ceil, prod
from typing import Any

from constants import (
    STREAMED_GENERATION_MAX_PARTITIONS,
)
from services.grid_partitioning import partition_count
from services.mesh_spacing import normalized_mesh_spacing


def estimated_grid_points(values: dict[str, Any], spacing_mm: float | None) -> int:
    """Estimate structured-grid points from dimensions and mesh spacing."""
    spacing = float(spacing_mm) if spacing_mm is not None else normalized_mesh_spacing(values["mesh"])
    dimensions = (values["length"], values["width"], values["height"])
    return prod(max(int(ceil(float(length) / spacing)) + 1, 2) for length in dimensions)


def requires_streaming(values: dict[str, Any], spacing_mm: float | None, point_limit: int) -> bool:
    """Return whether the estimated full grid exceeds the safe in-memory limit."""
    return estimated_grid_points(values, spacing_mm) > int(point_limit)


def streamed_partition_fits(
    values: dict[str, Any],
    spacing_mm: float,
    target_voxels: int,
) -> bool:
    """Return whether adaptive XYZ partitioning stays within the work guard."""
    spacing = max(float(spacing_mm), 1e-9)
    points = tuple(
        max(int(ceil(float(values[key]) / spacing)) + 1, 2)
        for key in ("length", "width", "height")
    )
    return partition_count(points, target_voxels) <= STREAMED_GENERATION_MAX_PARTITIONS
