from __future__ import annotations

from collections.abc import Sequence

from dataclasses import dataclass
from typing import Any, Union

import numpy as np

from core.analysis import MeshStats
from services.conical_support_base_section import TPMS_BASE_SECTION_KEY, tpms_has_nominal_base
from services.fdm_printing_metadata import add_fdm_profile, append_fdm_description
from services.fusion_density_field import build_fusion_density_field
from services.merge_coordinate import normalized_merge_axis_label
from services.mesh_chunk import MeshChunk
from services.model_entities import GeneratedModel
from services.model_service_constants import (
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_CENTER_Y_KEY,
    CORE_LAYER_CENTER_Z_KEY,
    CORE_LAYER_COORDINATES_ENABLED_KEY,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_HEIGHT_Z_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_RANGE_FROM_KEY,
    CORE_LAYER_RANGE_TO_KEY,
    CORE_LAYER_SUBTRACT_CENTER_X_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Y_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Z_KEY,
    CORE_LAYER_SUBTRACT_ENABLED_KEY,
    CORE_LAYER_SUBTRACT_HEIGHT_KEY,
    CORE_LAYER_SUBTRACT_LENGTH_X_KEY,
    CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY,
    CORE_LAYER_VOLUME_SHAPE_KEY,
    CORE_LAYER_SUBTRACT_WIDTH_Y_KEY,
    CORE_LAYER_WIDTH_Y_KEY,
    CORE_LAYER_DEBUG_PREFIX,
    CORE_LAYER_ENABLED_KEY,
    CORE_LAYERS_MODE,
    DEFAULT_FUSION_AXIS,
    DENSITY_VISUALIZATION_LABEL,
    FIELD_VIEW_LABEL_IMPLICIT,
    FUSION_AXIS_KEY,
    FUSION_RESULT_MODES,
    FUSION_VOLUME_ORDER_KEY,
    MERGE_AXIS_KEY,
    OVERLAY_AXIS_DEBUG_PREFIX,
    OVERLAY_STRUCTURE_LABEL_PREFIX,
    STRUCTURE_DEFAULT_PREFIX,
)
from services.hybrid_structure_metrics_constants import HYBRID_STRUCTURE_METRICS_KEY
from services.model_service_fields import _resolution_profile
from services.sequential_structure_boundaries import structure_boundaries
from services.model_title_builder import build_model_title
from services.negative_geometry_constants import NEGATIVE_DESCRIPTION_SUFFIX, NEGATIVE_GEOMETRY_KEY
from services.solid_volume_constants import (
    SOLID_TRANSFORM_COMPONENTS_KEY,
    SOLID_TRANSFORM_LENGTHS_KEY,
    SOLID_TRANSFORM_SYSTEM_KEY,
)


@dataclass(frozen=True)
class ModelAssemblyInput:
    """Input data needed to assemble the generated model result."""

    mode: str
    values: dict[str, Any]
    vertices: np.ndarray
    faces: np.ndarray
    stats: MeshStats
    thickness_field: Union[np.ndarray, float]
    visualization_field: Union[np.ndarray, float, None]
    visualization_label: str
    description: str
    timings: dict[str, float]
    sandwich_enabled: bool
    sandwich_thickness: float
    sandwich_panel_visual_scalar: float | None
    wall_layer_parts: dict[str, dict[str, np.ndarray]] | None
    mesh_points: int
    mesh_spacing_mm: float | None
    dims: np.ndarray
    point_counts: np.ndarray
    point_budget: int | None
    real_x: np.ndarray
    real_y: np.ndarray
    real_z: np.ndarray
    field_values: np.ndarray
    hybrid_structure_metrics: list[dict[str, Any]] | None = None
    solid_signed_field: np.ndarray | None = None
    mesh_chunks: Sequence[MeshChunk] = ()


def assemble_generated_model(input_data: ModelAssemblyInput) -> GeneratedModel:
    """Build a GeneratedModel from computed geometry and metadata."""
    return GeneratedModel(**_generated_model_kwargs(input_data))


def _generated_model_kwargs(input_data: ModelAssemblyInput) -> dict[str, Any]:
    return {
        **_base_model_kwargs(input_data),
        **_metadata_model_kwargs(input_data),
        **_field_view_model_kwargs(input_data),
        "wall_layer_parts": input_data.wall_layer_parts,
        "solid_signed_field": input_data.solid_signed_field,
        "solid_point_transform": _solid_point_transform(input_data),
        "mesh_chunks": input_data.mesh_chunks,
    }


def _solid_point_transform(input_data: ModelAssemblyInput) -> dict[str, Any] | None:
    if not input_data.values.get("twist_after_generated"):
        return None
    lower = np.asarray(_grid_min(input_data), dtype=float)
    upper = np.asarray(_grid_max(input_data), dtype=float)
    return {
        SOLID_TRANSFORM_LENGTHS_KEY: tuple(float(value) for value in upper - lower),
        SOLID_TRANSFORM_SYSTEM_KEY: str(input_data.values.get("twist_system", "cartesian")),
        SOLID_TRANSFORM_COMPONENTS_KEY: dict(input_data.values.get("twist_components", {})),
    }


def _base_model_kwargs(input_data: ModelAssemblyInput) -> dict[str, Any]:
    visualization_field, visualization_label = _visualization_data(input_data)
    return {
        "vertices": input_data.vertices,
        "faces": input_data.faces,
        "stats": input_data.stats,
        "thickness_field": input_data.thickness_field,
        "visualization_field": visualization_field,
        "visualization_label": visualization_label,
        "description": _base_description(input_data),
    }


def _visualization_data(
    input_data: ModelAssemblyInput,
) -> tuple[np.ndarray | float | None, str]:
    density_field = build_fusion_density_field(
        input_data.mode,
        input_data.values,
        input_data.solid_signed_field,
        tuple(float(value) for value in input_data.dims),
    )
    if density_field is None:
        return input_data.visualization_field, input_data.visualization_label
    return density_field, DENSITY_VISUALIZATION_LABEL


def _base_description(input_data: ModelAssemblyInput) -> str:
    description = _append_wall_description(input_data.description, input_data.values)
    if input_data.values.get(NEGATIVE_GEOMETRY_KEY):
        description = f"{description} | {NEGATIVE_DESCRIPTION_SUFFIX}"
    return append_fdm_description(description, input_data.values)


def _append_wall_description(description: str, values: dict[str, Any]) -> str:
    if not values.get("wall_layers_enabled"):
        return description
    return f"{description} | Wall Layers {_wall_description(values)}"


def _wall_description(values: dict[str, Any]) -> str:
    span = float(values.get("wall_layer_solid_thickness_mm", 0.0) or 0.0)
    thickness = float(values.get("wall_layer_thickness", 0.0) or 0.0)
    gap = float(values.get("wall_layer_gap", 0.0) or 0.0)
    count = int(values.get("wall_layer_count", 0) or 0)
    return f"{count}x{thickness:.3g} mm gap={gap:.3g} mm span~{span:.3g} mm"


def _metadata_model_kwargs(input_data: ModelAssemblyInput) -> dict[str, Any]:
    return {
        "title": build_model_title(input_data.mode, input_data.values),
        "profile": _build_profile(input_data),
        "grid_min": _grid_min(input_data),
        "grid_max": _grid_max(input_data),
        "grid_shape": _int3(input_data.field_values.shape),
        "debug_label": _build_debug_label(input_data.mode, input_data.values),
        "overlay_info": _build_overlay_info(input_data.mode, input_data.values),
    }


def _field_view_model_kwargs(input_data: ModelAssemblyInput) -> dict[str, Any]:
    return {
        "field_view_field": input_data.field_values.astype(np.float32, copy=False),
        "field_view_label": FIELD_VIEW_LABEL_IMPLICIT,
    }


def _build_profile(input_data: ModelAssemblyInput) -> dict[str, Any]:
    profile = dict(input_data.timings)
    if tpms_has_nominal_base(input_data.values):
        profile[TPMS_BASE_SECTION_KEY] = True
    add_fdm_profile(profile, input_data.values)
    _add_sandwich_profile(profile, input_data)
    _add_wall_profile(profile, input_data)
    _add_boundary_profile(profile, input_data.values)
    if input_data.hybrid_structure_metrics:
        profile[HYBRID_STRUCTURE_METRICS_KEY] = input_data.hybrid_structure_metrics
    profile.update(_resolution_data(input_data))
    return profile


def _add_sandwich_profile(profile: dict[str, Any], input_data: ModelAssemblyInput) -> None:
    if not input_data.sandwich_enabled or input_data.sandwich_panel_visual_scalar is None:
        return
    profile["sandwich_panel_thickness"] = float(input_data.sandwich_thickness)
    profile["sandwich_panel_visual_scalar"] = float(input_data.sandwich_panel_visual_scalar)
    profile["sandwich_axis"] = str(input_data.values.get("sandwich_axis", "z"))


def _add_wall_profile(profile: dict[str, Any], input_data: ModelAssemblyInput) -> None:
    if not input_data.wall_layer_parts:
        return
    profile["wall_total_thickness_mm"] = float(input_data.values.get("wall_total_thickness_mm", 0.0) or 0.0)
    profile["wall_layer_thickness"] = float(input_data.values.get("wall_layer_thickness", 0.0) or 0.0)
    profile["wall_layer_gap"] = float(input_data.values.get("wall_layer_gap", 0.0) or 0.0)
    profile["wall_layer_count"] = int(input_data.values.get("wall_layer_count", 0) or 0)
    profile["wall_layer_solid_thickness_mm"] = float(input_data.values.get("wall_layer_solid_thickness_mm", 0.0) or 0.0)


def _add_boundary_profile(profile: dict[str, Any], values: dict[str, Any]) -> None:
    if values.get("boundary_layers_enabled"):
        profile["boundary_layer_thickness"] = float(values.get("boundary_layer_thickness", 0.0) or 0.0)


def _resolution_data(input_data: ModelAssemblyInput) -> dict[str, float]:
    return _resolution_profile(
        requested_mesh=int(input_data.mesh_points),
        requested_spacing_mm=input_data.mesh_spacing_mm,
        grid_lengths=_grid_lengths(input_data),
        dims=np.asarray(input_data.dims, dtype=float),
        point_counts=input_data.point_counts,
        point_budget=input_data.point_budget,
    )


def _grid_lengths(input_data: ModelAssemblyInput) -> np.ndarray:
    return np.asarray([
        _axis_length(input_data.real_x),
        _axis_length(input_data.real_y),
        _axis_length(input_data.real_z),
    ], dtype=float)


def _axis_length(grid: np.ndarray) -> float:
    values = np.asarray(grid, dtype=float)
    return float(np.max(values) - np.min(values)) if values.size else 0.0


def _build_overlay_info(mode: str, values: dict[str, Any]) -> dict[str, Any] | None:
    if mode not in FUSION_RESULT_MODES:
        return None
    structures = values.get("structures", [])
    axis = _fusion_axis(values)
    return {
        "mode": mode,
        "axis": axis,
        "coordinates_enabled": values.get(CORE_LAYER_COORDINATES_ENABLED_KEY),
        FUSION_VOLUME_ORDER_KEY: bool(mode != CORE_LAYERS_MODE and values.get(CORE_LAYER_ENABLED_KEY)),
        "boundaries": structure_boundaries(values.get("merge_regions", []), len(structures) - 1).tolist(),
        "structures": _overlay_structures(structures),
    }


def _build_debug_label(mode: str, values: dict[str, Any]) -> str:
    if mode not in FUSION_RESULT_MODES:
        return ""
    parts = [_debug_structure(index, structure) for index, structure in enumerate(values.get("structures", []))]
    prefix = CORE_LAYER_DEBUG_PREFIX if mode == CORE_LAYERS_MODE or values.get(CORE_LAYER_ENABLED_KEY) else OVERLAY_AXIS_DEBUG_PREFIX
    parts.append(f"{prefix}={_fusion_axis(values)}")
    return " | ".join(parts)


def _overlay_structures(structures: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [_overlay_structure(index, structure) for index, structure in enumerate(structures)]


def _overlay_structure(index: int, structure: dict[str, Any]) -> dict[str, Any]:
    payload = {
        "label": f"{OVERLAY_STRUCTURE_LABEL_PREFIX}{index + 1}",
        "generator": str(structure.get("tpms", structure.get("name", _default_structure_name(index)))),
        "color": str(structure.get("color", "")),
    }
    _add_core_layer_range_overlay(payload, structure)
    return payload


def _add_core_layer_range_overlay(payload: dict[str, Any], structure: dict[str, Any]) -> None:
    keys = (
        CORE_LAYER_RANGE_FROM_KEY, CORE_LAYER_RANGE_TO_KEY, CORE_LAYER_HEIGHT_Z_KEY,
        CORE_LAYER_CENTER_X_KEY, CORE_LAYER_CENTER_Y_KEY, CORE_LAYER_CENTER_Z_KEY,
        CORE_LAYER_LENGTH_X_KEY, CORE_LAYER_WIDTH_Y_KEY, CORE_LAYER_HEIGHT_KEY,
        CORE_LAYER_SUBTRACT_CENTER_X_KEY, CORE_LAYER_SUBTRACT_CENTER_Y_KEY,
        CORE_LAYER_SUBTRACT_CENTER_Z_KEY, CORE_LAYER_SUBTRACT_LENGTH_X_KEY,
        CORE_LAYER_SUBTRACT_WIDTH_Y_KEY, CORE_LAYER_SUBTRACT_HEIGHT_KEY,
    )
    for key in keys:
        if key in structure:
            payload[key] = float(structure.get(key, 0.0) or 0.0)
    if CORE_LAYER_SUBTRACT_ENABLED_KEY in structure:
        payload[CORE_LAYER_SUBTRACT_ENABLED_KEY] = bool(structure.get(CORE_LAYER_SUBTRACT_ENABLED_KEY))
    for key in (CORE_LAYER_VOLUME_SHAPE_KEY, CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY):
        if key in structure:
            payload[key] = str(structure.get(key, ""))


def _debug_structure(index: int, structure: dict[str, Any]) -> str:
    return f"{OVERLAY_STRUCTURE_LABEL_PREFIX}{index + 1}={structure.get('tpms', structure.get('name', ''))}"


def _default_structure_name(index: int) -> str:
    return f"{STRUCTURE_DEFAULT_PREFIX} {index + 1}"


def _fusion_axis(values: dict[str, Any]) -> str:
    return normalized_merge_axis_label(str(values.get(MERGE_AXIS_KEY, values.get(FUSION_AXIS_KEY, DEFAULT_FUSION_AXIS))))


def _grid_min(input_data: ModelAssemblyInput) -> tuple[float, float, float]:
    return (float(np.min(input_data.real_x)), float(np.min(input_data.real_y)), float(np.min(input_data.real_z)))


def _grid_max(input_data: ModelAssemblyInput) -> tuple[float, float, float]:
    return (float(np.max(input_data.real_x)), float(np.max(input_data.real_y)), float(np.max(input_data.real_z)))


def _int3(values: Any) -> tuple[int, int, int]:
    array = np.asarray(values, dtype=int).reshape(-1)
    return (int(array[0]), int(array[1]), int(array[2]))
