from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.ndimage import map_coordinates, shift

from core.analysis import MeshStats, extract_solid_mesh
from services.merge_methods import MergeContext, MergeFieldState, merge_method_by_display_name
from services.merge_methods.no_merge_constants import NO_MERGE_KEY
from services.mesh_scalar_sampling import sample_volume_field
from services.mesh_spacing import normalized_mesh_spacing
from services.model_entities import GeneratedModel
from services.region_contact_merge_constants import (
    CONTACT_MERGE_EXTERIOR_SCALE,
    CONTACT_MERGE_FIELD_EPSILON,
    CONTACT_MERGE_MIN_AXIS_POINTS,
    CONTACT_MERGE_MODE,
    CONTACT_MERGE_PROFILE_KEY,
    CONTACT_MERGE_SAMPLE_CHUNK_SIZE,
)
from services.region_project_domain import RegionProject, TransitionRecipe
from services.region_project_fields import _contact_axis, _mesh_stats_from_vertices_faces, _penetrating_region_selection
from services.region_project_repository import normalize_merge_method_name


@dataclass(frozen=True)
class _ContactGrid:
    axes: tuple[np.ndarray, np.ndarray, np.ndarray]
    coordinates: tuple[np.ndarray, np.ndarray, np.ndarray]
    lower: np.ndarray
    upper: np.ndarray
    spacing: float


@dataclass(frozen=True)
class _MergedField:
    signed: np.ndarray
    sources: dict[str, np.ndarray]
    methods: tuple[str, ...]


@dataclass
class _FieldComponent:
    members: set[str]
    signed: np.ndarray


def merge_contact_region_models(
    project: RegionProject,
    region_models: dict[str, GeneratedModel],
    interphase_models: list[dict[str, Any]],
) -> GeneratedModel | None:
    """Apply configured CAD contact methods in shared signed-field space."""
    if not project.transitions or len(region_models) < 2:
        return None
    from services.bounded_contact_merge import maybe_merge_bounded_contacts

    bounded=maybe_merge_bounded_contacts(project,region_models,interphase_models)
    if bounded is not None:
        return bounded
    grid = _contact_grid(project, region_models)
    sources = _source_fields(project, region_models, grid)
    merged = _merge_transition_fields(project, region_models, grid, sources)
    return _merged_model(project, region_models, interphase_models, grid, merged)


def _contact_grid(project: RegionProject, models: dict[str, GeneratedModel]) -> _ContactGrid:
    from services.model_mesh_parts import model_mesh_bounds

    bounds=[model_mesh_bounds(model) for model in models.values()]
    spacing = min(normalized_mesh_spacing(recipe.mesh) for recipe in project.regions)
    lower,upper=np.min([pair[0] for pair in bounds],axis=0),np.max([pair[1] for pair in bounds],axis=0)
    axes = tuple(_grid_axis(lower[index], upper[index], spacing) for index in range(3))
    coordinates = tuple(np.meshgrid(*axes, indexing="ij", sparse=True))
    return _ContactGrid(axes, coordinates, lower, upper, spacing)


def _grid_axis(lower: float, upper: float, spacing: float) -> np.ndarray:
    count = max(int(np.ceil((float(upper) - float(lower)) / spacing)) + 1, CONTACT_MERGE_MIN_AXIS_POINTS)
    return np.linspace(lower, upper, count, dtype=np.float32)


def _source_fields(
    project: RegionProject,
    models: dict[str, GeneratedModel],
    grid: _ContactGrid,
) -> dict[str, np.ndarray]:
    recipes = {recipe.name: recipe for recipe in project.regions}
    return {name: _model_field(models[name], grid, recipes[name].family) for name in recipes}


def _model_field(model: GeneratedModel, grid: _ContactGrid, family: str) -> np.ndarray:
    field = getattr(model, "solid_signed_field", None)
    if getattr(model,"solid_field_store",None) is not None or isinstance(field, np.ndarray) and field.ndim == 3 and min(field.shape) > 1:
        sampled = _sample_source_field(model, field, grid)
    else:
        sampled = _mesh_signed_distance(model, grid)
    return _normalized_signed_field(sampled, family)


def _sample_source_field(model: GeneratedModel, field: np.ndarray, grid: _ContactGrid) -> np.ndarray:
    output = np.empty(tuple(len(axis) for axis in grid.axes), dtype=np.float32)
    for start in range(0, output.shape[0], CONTACT_MERGE_SAMPLE_CHUNK_SIZE):
        stop = min(start + CONTACT_MERGE_SAMPLE_CHUNK_SIZE, output.shape[0])
        output[start:stop] = _sample_source_chunk(model, field, grid, start, stop)
    return output


def _sample_source_chunk(
    model: GeneratedModel, field: np.ndarray, grid: _ContactGrid, start: int, stop: int,
) -> np.ndarray:
    lower = np.asarray(model.grid_min, dtype=np.float32)
    upper = np.asarray(model.grid_max, dtype=np.float32)
    points = np.meshgrid(grid.axes[0][start:stop], grid.axes[1], grid.axes[2], indexing="ij")
    store=getattr(model,"solid_field_store",None)
    shape=store.shape if store is not None else field.shape
    coordinates = [((points[index] - lower[index]) / max(upper[index] - lower[index], CONTACT_MERGE_FIELD_EPSILON)) * (shape[index] - 1) for index in range(3)]
    exterior = max(grid.spacing * CONTACT_MERGE_EXTERIOR_SCALE, CONTACT_MERGE_FIELD_EPSILON)
    if store is not None:
        return store.sample(coordinates,cval=exterior)
    return map_coordinates(field, coordinates, order=1, mode="constant", cval=exterior).astype(np.float32, copy=False)


def _mesh_signed_distance(model: GeneratedModel, grid: _ContactGrid) -> np.ndarray:
    if getattr(model,"mesh_chunks",()):
        from services.chunked_surface_sampling import sample_chunked_surface

        return sample_chunked_surface(model,grid.axes)
    import pyvista as pv

    faces = np.column_stack((np.full(len(model.faces), 3, dtype=np.int32), model.faces)).ravel()
    surface = pv.PolyData(np.asarray(model.vertices, dtype=np.float32), faces).triangulate().clean()
    points = np.column_stack([np.broadcast_to(axis, tuple(len(item) for item in grid.axes)).ravel() for axis in grid.coordinates])
    sampled = pv.PolyData(points).compute_implicit_distance(surface)
    return np.asarray(sampled["implicit_distance"], dtype=np.float32).reshape(tuple(len(axis) for axis in grid.axes))


def _normalized_signed_field(field: np.ndarray, _family: str) -> np.ndarray:
    from core.tiled_generation_context import tiled_generation_state

    tiled=tiled_generation_state()
    if tiled is not None:
        return tiled.normalized_signed(field)
    values = np.asarray(field, dtype=np.float32)
    finite = np.abs(values[np.isfinite(values)])
    scale_value = float(np.percentile(finite, 90.0)) if finite.size else 1.0
    scale_value = max(scale_value, CONTACT_MERGE_FIELD_EPSILON)
    return np.clip(values / scale_value, -4.0, 4.0).astype(np.float32, copy=False)


def _merge_transition_fields(
    project: RegionProject,
    models: dict[str, GeneratedModel],
    grid: _ContactGrid,
    sources: dict[str, np.ndarray],
) -> _MergedField:
    components: list[_FieldComponent] = []
    methods: list[str] = []
    for transition in project.transitions:
        pair, method_name = _merge_component_pair(transition, models, grid, sources, components)
        _replace_components(components, transition, pair)
        methods.append(method_name)
    signed = _combine_components(components, sources)
    return _MergedField(signed, sources, tuple(methods))


def _merge_component_pair(
    transition: TransitionRecipe,
    models: dict[str, GeneratedModel],
    grid: _ContactGrid,
    sources: dict[str, np.ndarray],
    components: list[_FieldComponent],
) -> tuple[np.ndarray, str]:
    left_component = _component_for(components, transition.left)
    right_component = _component_for(components, transition.right)
    left, right = _penetrated_fields(transition, models, grid, sources, _method_key(transition))
    left = left_component.signed if left_component is not None else left
    right = right_component.signed if right_component is not None else right
    return _apply_pair_method(transition, models, grid, left, right)


def _component_for(components: list[_FieldComponent], name: str) -> _FieldComponent | None:
    return next((component for component in components if name in component.members), None)


def _replace_components(
    components: list[_FieldComponent], transition: TransitionRecipe, signed: np.ndarray,
) -> None:
    matched = [item for item in components if transition.left in item.members or transition.right in item.members]
    members = {transition.left, transition.right}
    for component in matched:
        members.update(component.members)
        components.remove(component)
    components.append(_FieldComponent(members, signed))


def _combine_components(components: list[_FieldComponent], sources: dict[str, np.ndarray]) -> np.ndarray:
    included = set().union(*(component.members for component in components)) if components else set()
    fields = [component.signed for component in components]
    fields.extend(field for name, field in sources.items() if name not in included)
    if not fields:
        raise ValueError("CAD contact merge has no source fields.")
    return np.minimum.reduce(fields).astype(np.float32, copy=False)


def _apply_pair_method(
    transition: TransitionRecipe,
    models: dict[str, GeneratedModel],
    grid: _ContactGrid,
    left: np.ndarray,
    right: np.ndarray,
) -> tuple[np.ndarray, str]:
    method = merge_method_by_display_name(normalize_merge_method_name(transition.method))
    context = _merge_context(transition, models, grid)
    state = method.apply(_field_state(transition.left, left), _field_state(transition.right, right), context, _merge_params(method, transition, grid, context))
    return state.as_signed().astype(np.float32, copy=False), method.display_name


def _method_key(transition: TransitionRecipe) -> str:
    return merge_method_by_display_name(normalize_merge_method_name(transition.method)).key


def _field_state(name: str, field: np.ndarray) -> MergeFieldState:
    zeros = np.zeros(field.shape, dtype=np.float32)
    return MergeFieldState(name, "cad", field, zeros, field, signed_field_authoritative=True)


def _penetrated_fields(
    transition: TransitionRecipe,
    models: dict[str, GeneratedModel],
    grid: _ContactGrid,
    sources: dict[str, np.ndarray],
    method_key: str,
) -> tuple[np.ndarray, np.ndarray]:
    left, right = sources[transition.left], sources[transition.right]
    tolerance = max(float(getattr(transition, "contact_tolerance", 0.0) or 0.0), 0.0)
    if tolerance <= 0.0 or method_key == NO_MERGE_KEY:
        return left, right
    selection = _penetrating_region_selection(transition, models[transition.left], models[transition.right])
    axis = _dominant_contact_axis(models[transition.left], models[transition.right])
    return _selected_penetration(left, right, selection, axis, tolerance / grid.spacing)


def _selected_penetration(
    left: np.ndarray, right: np.ndarray, selection: str, axis: tuple[int, int], voxels: float,
) -> tuple[np.ndarray, np.ndarray]:
    left_result = _extend_field(left, axis[0], axis[1] * voxels) if selection in {"left", "both"} else left
    right_result = _extend_field(right, axis[0], -axis[1] * voxels) if selection in {"right", "both"} else right
    return left_result, right_result


def _extend_field(field: np.ndarray, axis_index: int, voxels: float) -> np.ndarray:
    from core.tiled_generation_context import tiled_generation_state

    tiled=tiled_generation_state()
    if tiled is not None:
        return tiled.shifted_field(field,axis_index,voxels)
    offsets = [0.0, 0.0, 0.0]
    offsets[axis_index] = float(voxels)
    exterior = float(np.max(field))
    moved = shift(field, offsets, order=1, mode="constant", cval=exterior, prefilter=False)
    return np.minimum(field, moved).astype(np.float32, copy=False)


def _dominant_contact_axis(left: GeneratedModel, right: GeneratedModel) -> tuple[int, int]:
    axis = _contact_axis(left, right)
    direction = np.array([1.0, 0.0, 0.0], dtype=np.float32) if axis is None else axis
    index = int(np.argmax(np.abs(direction)))
    return index, 1 if direction[index] >= 0.0 else -1


def _merge_context(transition: TransitionRecipe, models: dict[str, GeneratedModel], grid: _ContactGrid) -> MergeContext:
    axis_index, sign = _dominant_contact_axis(models[transition.left], models[transition.right])
    normalized = (grid.coordinates[axis_index] - grid.lower[axis_index]) / max(grid.upper[axis_index] - grid.lower[axis_index], CONTACT_MERGE_FIELD_EPSILON)
    coord = normalized if sign > 0 else 1.0 - normalized
    boundary = _contact_boundary(models[transition.left], models[transition.right], axis_index, sign, grid)
    real = tuple(grid.coordinates[index] - grid.lower[index] for index in range(3))
    axis_label = ("X", "Y", "Z")[axis_index]
    return MergeContext(axis_label, coord, real[0], real[1], real[2], tuple(grid.upper - grid.lower), boundary, 0, 2)


def _contact_boundary(left: GeneratedModel, right: GeneratedModel, axis: int, sign: int, grid: _ContactGrid) -> float:
    from services.model_mesh_parts import model_mesh_bounds

    left_bounds,right_bounds=model_mesh_bounds(left),model_mesh_bounds(right)
    left_edge=left_bounds[1 if sign>0 else 0][axis]
    right_edge=right_bounds[0 if sign>0 else 1][axis]
    physical = 0.5 * (float(left_edge) + float(right_edge))
    normalized = (physical - grid.lower[axis]) / max(grid.upper[axis] - grid.lower[axis], CONTACT_MERGE_FIELD_EPSILON)
    return float(normalized if sign > 0 else 1.0 - normalized)


def _merge_params(method: Any, transition: TransitionRecipe, grid: _ContactGrid, context: MergeContext) -> dict[str, Any]:
    params = method.default_parameters()
    params.update(getattr(transition, "parameters", {}) or {})
    axis = ("X", "Y", "Z").index(context.axis)
    tolerance = float(getattr(transition, "contact_tolerance", 0.0) or 0.0) / max(context.lengths[axis], CONTACT_MERGE_FIELD_EPSILON)
    for key in ("blend_width", "transition_width"):
        if key in params:
            params[key] = max(float(params[key]), tolerance * 2.0, grid.spacing / max(context.lengths[axis], grid.spacing))
    return params


def _merged_model(
    project: RegionProject,
    models: dict[str, GeneratedModel],
    interphases: list[dict[str, Any]],
    grid: _ContactGrid,
    merged: _MergedField,
) -> GeneratedModel:
    vertices, faces = extract_solid_mesh(merged.signed, *_dense_coordinates(grid))
    vertices, faces, ranges = _ordered_region_faces(project, vertices, faces, grid, merged.sources)
    vertices, faces, ranges = _append_interphases(vertices, faces, ranges, interphases)
    return _build_model(project, models, interphases, grid, merged, vertices, faces, ranges)


def _dense_coordinates(grid: _ContactGrid) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    shape = tuple(len(axis) for axis in grid.axes)
    return tuple(np.broadcast_to(axis, shape) for axis in grid.coordinates)


def _ordered_region_faces(
    project: RegionProject, vertices: np.ndarray, faces: np.ndarray, grid: _ContactGrid, sources: dict[str, np.ndarray],
) -> tuple[np.ndarray, np.ndarray, list[dict[str, Any]]]:
    if not len(faces):
        return vertices, faces, []
    centers = vertices[faces].mean(axis=1)
    values = np.vstack([np.abs(sample_volume_field(sources[item.name], centers, grid.lower, grid.upper)) for item in project.regions])
    owners = np.argmin(values, axis=0)
    order = np.argsort(owners, kind="stable")
    return vertices, faces[order], _region_ranges(project, owners[order])


def _region_ranges(project: RegionProject, owners: np.ndarray) -> list[dict[str, Any]]:
    ranges: list[dict[str, Any]] = []
    start = 0
    for index, recipe in enumerate(project.regions):
        count = int(np.count_nonzero(owners == index))
        ranges.append({"name": recipe.name, "color": recipe.color, "transparent": recipe.transparent, "hidden": recipe.hidden, "invisibility": recipe.invisibility, "start": start, "end": start + count})
        start += count
    return ranges


def _append_interphases(
    vertices: np.ndarray, faces: np.ndarray, ranges: list[dict[str, Any]], interphases: list[dict[str, Any]],
) -> tuple[np.ndarray, np.ndarray, list[dict[str, Any]]]:
    for item in interphases:
        model = item["model"]
        start, vertex_offset = len(faces), len(vertices)
        vertices = np.vstack((vertices, np.asarray(model.vertices, dtype=np.float32)))
        faces = np.vstack((faces, np.asarray(model.faces, dtype=np.int32) + vertex_offset))
        ranges.append({"name": item["name"], "color": item["color"], "transparent": False, "hidden": False, "invisibility": 0, "start": start, "end": len(faces), "interphase": True})
    return vertices, faces, ranges


def _build_model(
    project: RegionProject,
    models: dict[str, GeneratedModel],
    interphases: list[dict[str, Any]],
    grid: _ContactGrid,
    merged: _MergedField,
    vertices: np.ndarray,
    faces: np.ndarray,
    ranges: list[dict[str, Any]],
) -> GeneratedModel:
    field_values, density_values = _vertex_fields(project, vertices, grid, merged.sources)
    warnings = [dict(item["warning"], name=item["name"]) for item in interphases if isinstance(item.get("warning"), dict)]
    profile = {CONTACT_MERGE_PROFILE_KEY: 1.0, "contact_count": float(len(project.transitions))}
    return GeneratedModel(vertices, faces, _safe_stats(vertices, faces), 0.0, density_values, "Region Density", "Region Designer", _description(project, merged), profile, tuple(grid.lower), tuple(grid.upper), merged.signed.shape, overlay_info={"mode": CONTACT_MERGE_MODE, "regions": ranges, "warnings": warnings}, field_view_field=field_values, field_view_label="Region Index", solid_signed_field=merged.signed)


def _vertex_fields(
    project: RegionProject, vertices: np.ndarray, grid: _ContactGrid, sources: dict[str, np.ndarray],
) -> tuple[np.ndarray, np.ndarray]:
    if not len(vertices):
        empty = np.empty(0, dtype=np.float32)
        return empty, empty
    values = np.vstack([np.abs(sample_volume_field(sources[item.name], vertices, grid.lower, grid.upper)) for item in project.regions])
    owners = np.argmin(values, axis=0)
    field = owners.astype(np.float32) + 1.0
    density = np.asarray([project.regions[index].density for index in owners], dtype=np.float32)
    return field, density


def _safe_stats(vertices: np.ndarray, faces: np.ndarray) -> MeshStats:
    if not len(vertices) or not len(faces):
        return MeshStats(0.0, 1.0, 0.0, 0.0)
    return _mesh_stats_from_vertices_faces(vertices, faces)


def _description(project: RegionProject, merged: _MergedField) -> str:
    regions = " | ".join(f"{item.name}={item.family}:{item.structure}" for item in project.regions)
    return f"{regions} | Contacts=" + ", ".join(merged.methods)
