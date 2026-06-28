"""Automatic selection policy for memory-bounded model generation."""

from math import ceil, prod
from typing import Any

from services.mesh_spacing import normalized_mesh_spacing


def estimated_grid_points(values: dict[str, Any], spacing_mm: float | None) -> int:
    """Estimate structured-grid points from dimensions and mesh spacing."""
    spacing = float(spacing_mm) if spacing_mm is not None else normalized_mesh_spacing(values["mesh"])
    dimensions = (values["length"], values["width"], values["height"])
    return prod(max(int(ceil(float(length) / spacing)) + 1, 2) for length in dimensions)


def requires_streaming(values: dict[str, Any], spacing_mm: float | None, point_limit: int) -> bool:
    """Return whether the estimated full grid exceeds the safe in-memory limit."""
    return estimated_grid_points(values, spacing_mm) > int(point_limit)

