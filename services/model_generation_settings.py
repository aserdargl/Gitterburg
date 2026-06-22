from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from constants import (
    MESH_AXIS_MIN_POINTS,
    MODEL_PREVIEW_MESH_MULTIPLIER,
    MODEL_PREVIEW_POINT_BUDGET,
)
from services.core_layer_geometry import core_layer_structures_have_physical_ranges
from services.model_service_constants import CORE_LAYER_PHYSICAL_POINT_BUDGET


WALL_LAYER_POINT_BUDGET = 900_000


@dataclass(frozen=True)
class GenerationResolutionSettings:
    """Resolved mesh and point-budget settings for a generation request."""

    mesh_points: int
    point_budget: int | None


def resolve_generation_resolution(
    values: dict[str, Any],
    mesh_pts_override: int | None,
    point_budget: int | None,
    is_preview: bool,
) -> GenerationResolutionSettings:
    """Resolve mesh density and point budget for a generation request."""
    mesh_points, resolved_budget = _resolve_mesh_points(values, mesh_pts_override, point_budget, is_preview)
    return GenerationResolutionSettings(mesh_points, point_budget_for_memory_sensitive_features(values, resolved_budget))


def point_budget_for_memory_sensitive_features(values: dict[str, Any], point_budget: int | None) -> int | None:
    """Cap the point budget when memory-sensitive features are enabled."""
    budget = point_budget
    if _has_physical_core_layers(values):
        budget = _capped_point_budget(budget, CORE_LAYER_PHYSICAL_POINT_BUDGET)
    if bool(values.get("wall_layers_enabled")):
        budget = _capped_point_budget(budget, WALL_LAYER_POINT_BUDGET)
    return budget


def _resolve_mesh_points(
    values: dict[str, Any],
    mesh_pts_override: int | None,
    point_budget: int | None,
    is_preview: bool,
) -> tuple[int, int | None]:
    if mesh_pts_override is not None:
        return mesh_pts_override, point_budget
    if is_preview:
        return _preview_mesh_points(values), point_budget or MODEL_PREVIEW_POINT_BUDGET
    return values["mesh"], point_budget


def _preview_mesh_points(values: dict[str, Any]) -> int:
    base_points = int(values["mesh"])
    preview_points = int(round(base_points * MODEL_PREVIEW_MESH_MULTIPLIER))
    return max(preview_points, MESH_AXIS_MIN_POINTS)


def _has_physical_core_layers(values: dict[str, Any]) -> bool:
    structures = values.get("structures", [])
    return isinstance(structures, list) and core_layer_structures_have_physical_ranges(structures)


def _capped_point_budget(point_budget: int | None, cap: int) -> int:
    if point_budget is None:
        return int(cap)
    return min(int(point_budget), int(cap))
