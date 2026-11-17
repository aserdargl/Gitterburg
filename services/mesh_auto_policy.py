from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from services.mesh_auto_spacing import AutoMeshResolution, auto_mesh_resolution
from services.mesh_auto_spacing_constants import (
    AUTO_MESH_ACTIVE_KEY,
    AUTO_MESH_ESTIMATED_POINTS_KEY,
    AUTO_MESH_FEATURE_LIMITED_KEY,
    AUTO_MESH_QUALITY_KEY,
)


def with_auto_mesh_resolution(
    values: Mapping[str, Any],
    dimensions: Sequence[object] | None = None,
    quality: str | None = None,
) -> dict[str, Any]:
    """Return generation values with feature-aware Auto Mesh metadata."""
    resolution = auto_mesh_resolution(values, dimensions, quality)
    result = dict(values)
    if quality is not None:
        result[AUTO_MESH_QUALITY_KEY] = quality
    _apply_resolution(result, resolution)
    return result


def _apply_resolution(
    values: dict[str, Any],
    resolution: AutoMeshResolution,
) -> None:
    values["mesh"] = resolution.spacing_mm
    values[AUTO_MESH_ACTIVE_KEY] = True
    values[AUTO_MESH_ESTIMATED_POINTS_KEY] = resolution.estimated_points
    values[AUTO_MESH_FEATURE_LIMITED_KEY] = resolution.feature_limited
