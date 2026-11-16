from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from services.model_entities import GeneratedModel
from services.region_project_domain import RegionProject, RegionRecipe
from services.region_project_fields import (
    _aggregate_model_stats,
    _field_has_variation,
    _mesh_stats_from_vertices_faces,
    _recipe_invisibility,
    _region_density_vertex_field,
    _region_index_vertex_field,
)


@dataclass
class _AssemblyParts:
    vertices_parts: list[np.ndarray] = field(default_factory=list)
    faces_parts: list[np.ndarray] = field(default_factory=list)
    face_ranges: list[dict[str, Any]] = field(default_factory=list)
    descriptions: list[str] = field(default_factory=list)
    vertex_offset: int = 0
    face_offset: int = 0


@dataclass(frozen=True)
class _AssemblyArrays:
    vertices: np.ndarray
    faces: np.ndarray
    field_values: np.ndarray
    gradient_values: np.ndarray


@dataclass
class _ReplacementParts:
    vertices_parts: list[np.ndarray] = field(default_factory=list)
    faces_parts: list[np.ndarray] = field(default_factory=list)
    field_value_parts: list[np.ndarray] = field(default_factory=list)
    gradient_value_parts: list[np.ndarray] = field(default_factory=list)
    face_ranges: list[dict[str, Any]] = field(default_factory=list)
    vertex_offset: int = 0
    face_offset: int = 0


def clone_generated_model(model: GeneratedModel) -> GeneratedModel:
    """Return an isolated copy of a generated model and render metadata."""
    return GeneratedModel(**_clone_payload(model))


def assemble_region_project_model(
    project: RegionProject,
    region_models: dict[str, GeneratedModel],
    interphase_models: list[dict[str, Any]],
) -> GeneratedModel:
    """Assemble generated region and interphase models into one project model."""
    sources=list(region_models.values())+[item["model"] for item in interphase_models]
    if any(getattr(model,"mesh_chunks",()) for model in sources) or sum(len(model.faces) for model in sources)>250_000:
        from services.chunked_region_assembly import assemble_chunked_regions

        return assemble_chunked_regions(project,region_models,interphase_models)
    parts = _combined_parts(project, region_models, interphase_models)
    arrays = _combined_arrays(project, parts)
    return GeneratedModel(**_project_model_payload(project, region_models, interphase_models, parts, arrays))


def replace_region_in_project_model(
    current_model: GeneratedModel,
    project: RegionProject,
    region_index: int,
    region_model: GeneratedModel,
) -> GeneratedModel:
    """Replace a single region mesh inside an assembled region project model."""
    if getattr(current_model,"mesh_chunks",()) or getattr(region_model,"mesh_chunks",()):
        from services.chunked_region_assembly import replace_chunked_region

        return replace_chunked_region(current_model,project,region_index,region_model)
    ranges = _replaceable_ranges(current_model, project, region_index)
    parts = _replacement_parts(current_model, project, region_index, region_model, ranges)
    arrays = _replacement_arrays(parts)
    return GeneratedModel(**_replacement_model_payload(current_model, parts, arrays))


def _clone_payload(model: GeneratedModel) -> dict[str, Any]:
    from services.chunked_region_assembly import copied_mesh_chunks

    return {
        "vertices": np.asarray(model.vertices, dtype=np.float32).copy(),
        "faces": np.asarray(model.faces, dtype=np.int32).copy(),
        "stats": model.stats,
        "thickness_field": getattr(model, "thickness_field", 0.0),
        "visualization_field": _copied_optional_array(getattr(model, "visualization_field", None)),
        "visualization_label": str(getattr(model, "visualization_label", "") or ""),
        "mesh_chunks":copied_mesh_chunks(model),
        "solid_field_store":getattr(model,"solid_field_store",None),
        "raw_field_store":getattr(model,"raw_field_store",None),
        "threshold_field_store":getattr(model,"threshold_field_store",None),
        **_clone_metadata_payload(model),
    }


def _clone_metadata_payload(model: GeneratedModel) -> dict[str, Any]:
    return {
        "title": getattr(model, "title", ""),
        "description": getattr(model, "description", ""),
        "profile": copy.deepcopy(getattr(model, "profile", {})),
        "grid_min": _float3(getattr(model, "grid_min", (0.0, 0.0, 0.0))),
        "grid_max": _float3(getattr(model, "grid_max", (1.0, 1.0, 1.0))),
        "grid_shape": _int3(getattr(model, "grid_shape", (1, 1, 1))),
        "overlay_info": copy.deepcopy(getattr(model, "overlay_info", None)),
        "field_view_field": _copied_optional_array(getattr(model, "field_view_field", None)),
        "field_view_label": getattr(model, "field_view_label", None),
        "solid_signed_field": _copied_optional_array(getattr(model, "solid_signed_field", None)),
        "solid_point_transform": copy.deepcopy(getattr(model, "solid_point_transform", None)),
    }


def _combined_parts(
    project: RegionProject,
    region_models: dict[str, GeneratedModel],
    interphase_models: list[dict[str, Any]],
) -> _AssemblyParts:
    parts = _AssemblyParts()
    for recipe in project.regions:
        _append_region_part(parts, recipe, region_models[recipe.name])
    for interphase in interphase_models:
        _append_interphase_part(parts, interphase)
    return parts


def _append_region_part(parts: _AssemblyParts, recipe: RegionRecipe, model: GeneratedModel) -> None:
    vertices = np.asarray(model.vertices, dtype=np.float32)
    faces = np.asarray(model.faces, dtype=np.int32)
    _append_geometry_part(parts, vertices, faces, _region_face_range(recipe), f"{recipe.name}={recipe.family}:{recipe.structure}")


def _append_interphase_part(parts: _AssemblyParts, interphase: dict[str, Any]) -> None:
    model = interphase["model"]
    vertices = np.asarray(model.vertices, dtype=np.float32)
    faces = np.asarray(model.faces, dtype=np.int32)
    _append_geometry_part(parts, vertices, faces, _interphase_face_range(interphase), _interphase_description(interphase))


def _append_geometry_part(
    parts: _AssemblyParts,
    vertices: np.ndarray,
    faces: np.ndarray,
    face_range: dict[str, Any],
    description: str,
) -> None:
    parts.vertices_parts.append(vertices)
    parts.faces_parts.append(faces + parts.vertex_offset)
    face_range.update({"start": parts.face_offset, "end": parts.face_offset + len(faces)})
    parts.face_ranges.append(face_range)
    parts.descriptions.append(description)
    parts.vertex_offset += len(vertices)
    parts.face_offset += len(faces)


def _combined_arrays(project: RegionProject, parts: _AssemblyParts) -> _AssemblyArrays:
    vertices = np.vstack(parts.vertices_parts).astype(np.float32, copy=False)
    faces = np.vstack(parts.faces_parts).astype(np.int32, copy=False)
    field_values = _combined_region_field_values(project, parts.vertices_parts)
    gradient_values = _combined_region_gradient_values(project, parts.vertices_parts)
    return _AssemblyArrays(vertices, faces, field_values, gradient_values)


def _combined_region_field_values(project: RegionProject, vertices_parts: list[np.ndarray]) -> np.ndarray:
    field_values = _region_index_vertex_field(vertices_parts[:len(project.regions)])
    return _append_interphase_field_values(field_values, len(project.regions), vertices_parts)


def _combined_region_gradient_values(project: RegionProject, vertices_parts: list[np.ndarray]) -> np.ndarray:
    gradient_values = _region_density_vertex_field(project, vertices_parts[:len(project.regions)])
    return _append_interphase_gradient_values(gradient_values, len(project.regions), vertices_parts)


def _append_interphase_field_values(field_values: np.ndarray, region_count: int, vertices_parts: list[np.ndarray]) -> np.ndarray:
    interphase_values = [np.full(len(vertices), float(region_count + index + 1), dtype=np.float32) for index, vertices in enumerate(vertices_parts[region_count:])]
    return np.concatenate([field_values, *interphase_values]).astype(np.float32, copy=False) if interphase_values else field_values


def _append_interphase_gradient_values(gradient_values: np.ndarray, region_count: int, vertices_parts: list[np.ndarray]) -> np.ndarray:
    interphase_values = [np.full(len(vertices), np.nan, dtype=np.float32) for vertices in vertices_parts[region_count:]]
    return np.concatenate([gradient_values, *interphase_values]).astype(np.float32, copy=False) if interphase_values else gradient_values


def _project_model_payload(
    project: RegionProject,
    region_models: dict[str, GeneratedModel],
    interphase_models: list[dict[str, Any]],
    parts: _AssemblyParts,
    arrays: _AssemblyArrays,
) -> dict[str, Any]:
    return {
        "vertices": arrays.vertices,
        "faces": arrays.faces,
        "stats": _aggregate_model_stats(_stats_parts(project, region_models, interphase_models), arrays.vertices),
        "thickness_field": 0.0,
        **_project_render_payload(project, region_models, interphase_models, parts, arrays),
    }


def _project_render_payload(
    project: RegionProject,
    region_models: dict[str, GeneratedModel],
    interphase_models: list[dict[str, Any]],
    parts: _AssemblyParts,
    arrays: _AssemblyArrays,
) -> dict[str, Any]:
    return {
        **_region_density_visual_payload(arrays.gradient_values),
        **_project_metadata_payload(project, region_models, parts),
        **_project_spatial_payload(arrays.vertices),
        "overlay_info": _project_overlay(parts, interphase_models),
        "field_view_field": arrays.field_values,
        "field_view_label": "Region Index",
    }


def _region_density_visual_payload(gradient_values: np.ndarray) -> dict[str, Any]:
    return {
        "visualization_field": gradient_values if _field_has_variation(gradient_values) else None,
        "visualization_label": "Region Density" if _field_has_variation(gradient_values) else "",
    }


def _project_metadata_payload(
    project: RegionProject,
    region_models: dict[str, GeneratedModel],
    parts: _AssemblyParts,
) -> dict[str, Any]:
    return {
        "title": "Region Designer",
        "description": " | ".join(parts.descriptions),
        "profile": _project_profile(project, region_models),
    }


def _project_spatial_payload(vertices: np.ndarray) -> dict[str, Any]:
    return {
        "grid_min": _float3(np.min(vertices, axis=0)),
        "grid_max": _float3(np.max(vertices, axis=0)),
        "grid_shape": (1, 1, 1),
    }


def _replacement_parts(
    current_model: GeneratedModel,
    project: RegionProject,
    region_index: int,
    region_model: GeneratedModel,
    ranges: list[dict[str, Any]],
) -> _ReplacementParts:
    parts = _ReplacementParts()
    for index, recipe in enumerate(project.regions):
        _append_replacement_part(parts, _replacement_geometry(current_model, region_model, ranges, index, region_index), recipe, index)
    return parts


def _append_replacement_part(parts: _ReplacementParts, geometry: tuple[np.ndarray, np.ndarray], recipe: RegionRecipe, index: int) -> None:
    vertices, faces = geometry
    field_values = np.full(len(vertices), float(index + 1), dtype=np.float32)
    gradient_values = np.full(len(vertices), float(recipe.density), dtype=np.float32)
    _append_replacement_geometry(parts, vertices, faces, field_values, gradient_values, _region_face_range(recipe))


def _append_replacement_geometry(
    parts: _ReplacementParts,
    vertices: np.ndarray,
    faces: np.ndarray,
    field_values: np.ndarray,
    gradient_values: np.ndarray,
    face_range: dict[str, Any],
) -> None:
    if len(vertices):
        _append_replacement_arrays(parts, vertices, faces, field_values, gradient_values)
    face_range.update({"start": parts.face_offset, "end": parts.face_offset + len(faces)})
    parts.face_ranges.append(face_range)
    parts.vertex_offset += len(vertices)
    parts.face_offset += len(faces)


def _append_replacement_arrays(
    parts: _ReplacementParts,
    vertices: np.ndarray,
    faces: np.ndarray,
    field_values: np.ndarray,
    gradient_values: np.ndarray,
) -> None:
    parts.vertices_parts.append(vertices)
    parts.faces_parts.append(faces + parts.vertex_offset)
    parts.field_value_parts.append(field_values)
    parts.gradient_value_parts.append(gradient_values)


def _replacement_geometry(
    current_model: GeneratedModel,
    region_model: GeneratedModel,
    ranges: list[dict[str, Any]],
    index: int,
    region_index: int,
) -> tuple[np.ndarray, np.ndarray]:
    if index == region_index:
        return np.asarray(region_model.vertices, dtype=np.float32), np.asarray(region_model.faces, dtype=np.int32)
    return _existing_region_geometry(current_model, ranges[index])


def _existing_region_geometry(current_model: GeneratedModel, region_range: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    current_vertices = np.asarray(current_model.vertices, dtype=np.float32)
    current_faces = np.asarray(current_model.faces, dtype=np.int32)
    start, end = _bounded_face_range(region_range, len(current_faces))
    faces_slice = current_faces[start:end]
    return _empty_geometry() if not faces_slice.size else _remapped_geometry(current_vertices, faces_slice)


def _remapped_geometry(current_vertices: np.ndarray, faces_slice: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    used = np.unique(faces_slice.reshape(-1))
    remap = np.full(len(current_vertices), -1, dtype=np.int32)
    remap[used] = np.arange(len(used), dtype=np.int32)
    return current_vertices[used], remap[faces_slice]


def _replacement_arrays(parts: _ReplacementParts) -> _AssemblyArrays:
    vertices = np.vstack(parts.vertices_parts).astype(np.float32, copy=False) if parts.vertices_parts else np.empty((0, 3), dtype=np.float32)
    faces = np.vstack(parts.faces_parts).astype(np.int32, copy=False) if parts.faces_parts else np.empty((0, 3), dtype=np.int32)
    field_values = _concatenate_or_empty(parts.field_value_parts)
    gradient_values = _concatenate_or_empty(parts.gradient_value_parts)
    return _AssemblyArrays(vertices, faces, field_values, gradient_values)


def _replacement_model_payload(
    current_model: GeneratedModel,
    parts: _ReplacementParts,
    arrays: _AssemblyArrays,
) -> dict[str, Any]:
    bounds_min, bounds_max = _bounds_for_arrays(arrays.vertices)
    return {
        "vertices": arrays.vertices,
        "faces": arrays.faces,
        "stats": _mesh_stats_from_vertices_faces(arrays.vertices, arrays.faces),
        "thickness_field": getattr(current_model, "thickness_field", 0.0),
        **_replacement_render_payload(current_model, parts, arrays, (bounds_min, bounds_max)),
    }


def _replacement_render_payload(
    current_model: GeneratedModel,
    parts: _ReplacementParts,
    arrays: _AssemblyArrays,
    bounds: tuple[np.ndarray, np.ndarray],
) -> dict[str, Any]:
    return {
        **_region_density_visual_payload(arrays.gradient_values),
        **_replacement_metadata_payload(current_model),
        **_bounds_payload(bounds),
        "overlay_info": {"mode": "regions", "regions": parts.face_ranges},
        "field_view_field": arrays.field_values,
        "field_view_label": "Region Index",
    }


def _bounds_payload(bounds: tuple[np.ndarray, np.ndarray]) -> dict[str, Any]:
    return {
        "grid_min": _float3(bounds[0]),
        "grid_max": _float3(bounds[1]),
        "grid_shape": (1, 1, 1),
    }


def _replacement_metadata_payload(current_model: GeneratedModel) -> dict[str, Any]:
    return {
        "title": getattr(current_model, "title", "Region Designer"),
        "description": getattr(current_model, "description", ""),
        "profile": getattr(current_model, "profile", {}),
    }


def _replaceable_ranges(current_model: GeneratedModel, project: RegionProject, region_index: int) -> list[dict[str, Any]]:
    overlay = getattr(current_model, "overlay_info", None)
    if not isinstance(overlay, dict) or overlay.get("mode") != "regions":
        raise ValueError("Current model does not contain replaceable region ranges.")
    ranges = list(overlay.get("regions", []))
    if region_index < 0 or region_index >= len(project.regions) or region_index >= len(ranges):
        raise IndexError("Region index is out of range.")
    return ranges


def _region_face_range(recipe: RegionRecipe) -> dict[str, Any]:
    return {
        "name": recipe.name,
        "family": recipe.family,
        "structure": recipe.structure,
        "color": recipe.color,
        "transparent": bool(getattr(recipe, "transparent", False)),
        "hidden": bool(getattr(recipe, "hidden", False)),
        "invisibility": _recipe_invisibility(recipe),
    }


def _interphase_face_range(interphase: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": interphase["name"],
        "family": interphase["family"],
        "structure": interphase["structure"],
        "color": interphase["color"],
        "shape": interphase.get("shape", "box"),
        "material": interphase.get("material", "Interphase"),
        "transparent": False,
        "hidden": False,
        "invisibility": 0,
    }


def _interphase_description(interphase: dict[str, Any]) -> str:
    return f"{interphase['name']}={interphase['family']}:{interphase['structure']}"


def _stats_parts(
    project: RegionProject,
    region_models: dict[str, GeneratedModel],
    interphase_models: list[dict[str, Any]],
) -> list[Any]:
    stats = [region_models[recipe.name].stats for recipe in project.regions]
    stats.extend(interphase["model"].stats for interphase in interphase_models)
    return stats


def _project_profile(project: RegionProject, region_models: dict[str, GeneratedModel]) -> dict[str, float]:
    profile = {
        "regions": float(len(project.regions)),
    }
    profile.update(_combined_resolution_profile(region_models))
    return profile


def _combined_resolution_profile(region_models: dict[str, GeneratedModel]) -> dict[str, float]:
    profiles = [_resolution_profile(model) for model in region_models.values() if _resolution_profile(model)]
    return {} if not profiles else _merged_resolution_profile(profiles)


def _merged_resolution_profile(profiles: list[dict[str, Any]]) -> dict[str, float]:
    first = profiles[0]
    return {
        "resolution_requested_mesh": max(float(p.get("resolution_requested_mesh", 0.0)) for p in profiles),
        "resolution_applied_mesh": min(float(p.get("resolution_applied_mesh", 0.0)) for p in profiles),
        **_first_axis_resolution(first),
        "resolution_requested_points": sum(float(p.get("resolution_requested_points", 0.0)) for p in profiles),
        "resolution_applied_points": sum(float(p.get("resolution_applied_points", 0.0)) for p in profiles),
        "resolution_point_budget": max(float(p.get("resolution_point_budget", 0.0)) for p in profiles),
        "resolution_budget_limited": 1.0 if any(float(p.get("resolution_budget_limited", 0.0)) >= 0.5 for p in profiles) else 0.0,
    }


def _first_axis_resolution(profile: dict[str, Any]) -> dict[str, float]:
    return {
        "resolution_requested_x": float(profile.get("resolution_requested_x", 0.0)),
        "resolution_requested_y": float(profile.get("resolution_requested_y", 0.0)),
        "resolution_requested_z": float(profile.get("resolution_requested_z", 0.0)),
        "resolution_applied_x": float(profile.get("resolution_applied_x", 0.0)),
        "resolution_applied_y": float(profile.get("resolution_applied_y", 0.0)),
        "resolution_applied_z": float(profile.get("resolution_applied_z", 0.0)),
    }


def _resolution_profile(model: GeneratedModel) -> dict[str, Any]:
    profile = getattr(model, "profile", {})
    return profile if isinstance(profile, dict) and "resolution_applied_points" in profile else {}


def _project_overlay(parts: _AssemblyParts, interphase_models: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "mode": "regions",
        "regions": parts.face_ranges,
        "warnings": _interphase_warnings(interphase_models),
    }


def _interphase_warnings(interphase_models: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"name": interphase["name"], **interphase["warning"]}
        for interphase in interphase_models
        if isinstance(interphase.get("warning"), dict)
    ]


def _bounded_face_range(region_range: dict[str, Any], face_count: int) -> tuple[int, int]:
    start = max(0, min(int(region_range.get("start", 0)), face_count))
    return start, max(start, min(int(region_range.get("end", start)), face_count))


def _bounds_for_arrays(vertices: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    if len(vertices):
        return np.min(vertices, axis=0), np.max(vertices, axis=0)
    return np.zeros(3, dtype=np.float32), np.ones(3, dtype=np.float32)


def _concatenate_or_empty(parts: list[np.ndarray]) -> np.ndarray:
    return np.concatenate(parts).astype(np.float32, copy=False) if parts else np.empty((0,), dtype=np.float32)


def _empty_geometry() -> tuple[np.ndarray, np.ndarray]:
    return np.empty((0, 3), dtype=np.float32), np.empty((0, 3), dtype=np.int32)


def _copied_optional_array(value: Any) -> Any:
    return value.copy() if isinstance(value, np.ndarray) else value


def _float3(values: Any) -> tuple[float, float, float]:
    array = np.asarray(values, dtype=float).reshape(-1)
    return (float(array[0]), float(array[1]), float(array[2]))


def _int3(values: Any) -> tuple[int, int, int]:
    array = np.asarray(values, dtype=int).reshape(-1)
    return (int(array[0]), int(array[1]), int(array[2]))
