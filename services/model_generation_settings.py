from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from constants import MESH_AXIS_MIN_POINTS, MODEL_PREVIEW_MESH_MULTIPLIER
from services.core_layer_geometry import (
    core_layer_structures_have_physical_ranges,
    core_layer_structures_have_volumes,
)
from services.mesh_spacing import normalized_mesh_spacing
from services.model_service_constants import (
    CORE_LAYER_COORDINATES_ENABLED_KEY,
    CORE_LAYER_PHYSICAL_POINT_BUDGET,
)


WALL_LAYER_POINT_BUDGET = 900_000


@dataclass(frozen=True)
class GenerationResolutionSettings:
    """Resolved mesh and point-budget settings for a generation request."""

    mesh_points: int
    mesh_spacing_mm: float | None
    point_budget: int | None


def resolve_generation_resolution(
    values: dict[str, Any],
    mesh_pts_override: int | None,
    point_budget: int | None,
    is_preview: bool,
) -> GenerationResolutionSettings:
    """Resolve mesh density and point budget for a generation request."""
    mesh_points, mesh_spacing_mm, resolved_budget = _resolve_mesh_points(values, mesh_pts_override, point_budget, is_preview)
    return GenerationResolutionSettings(mesh_points, mesh_spacing_mm, point_budget_for_memory_sensitive_features(values, resolved_budget))


def point_budget_for_memory_sensitive_features(values: dict[str, Any], point_budget: int | None) -> int | None:
    """Cap the point budget when memory-sensitive features are enabled."""
    budget = point_budget
    if _should_cap_physical_core_layers(values):
        budget = _capped_point_budget(budget, CORE_LAYER_PHYSICAL_POINT_BUDGET)
    if bool(values.get("wall_layers_enabled")):
        budget = _capped_point_budget(budget, WALL_LAYER_POINT_BUDGET)
    return budget


def _resolve_mesh_points(
    values: dict[str, Any],
    mesh_pts_override: int | None,
    point_budget: int | None,
    is_preview: bool,
) -> tuple[int, float | None, int | None]:
    if mesh_pts_override is not None:
        return mesh_pts_override, None, point_budget
    if is_preview:
        return _legacy_mesh_points(values), preview_mesh_spacing(values), point_budget
    return _legacy_mesh_points(values), _mesh_spacing(values), point_budget


def _legacy_mesh_points(values: dict[str, Any]) -> int:
    spacing = _mesh_spacing(values)
    return max(int(round(1.0 / spacing)), MESH_AXIS_MIN_POINTS)


def _mesh_spacing(values: dict[str, Any]) -> float:
    return normalized_mesh_spacing(values["mesh"])


def preview_mesh_spacing(values: dict[str, Any]) -> float:
    """Return the coarser millimeter spacing used by interactive previews."""
    spacing = _mesh_spacing(values)
    return spacing / max(float(MODEL_PREVIEW_MESH_MULTIPLIER), 1e-9)


def _has_physical_core_layers(values: dict[str, Any]) -> bool:
    structures = values.get("structures", [])
    if not isinstance(structures, list):
        return False
    return core_layer_structures_have_volumes(structures) or core_layer_structures_have_physical_ranges(structures)


def _should_cap_physical_core_layers(values: dict[str, Any]) -> bool:
    """Keep the Core Layers guard without degrading Fusion/Nested output."""
    return (
        values.get(CORE_LAYER_COORDINATES_ENABLED_KEY) is not False
        and _has_physical_core_layers(values)
    )


def _capped_point_budget(point_budget: int | None, cap: int) -> int:
    if point_budget is None:
        return int(cap)
    return min(int(point_budget), int(cap))
