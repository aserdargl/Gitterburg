from __future__ import annotations

import logging
from typing import Any

import numpy as np

from constants import DEFAULT_TPMS_ITEM
from core.analysis import MeshStats
from services.mesh_scalar_sampling import sample_volume_field
from services.merge_methods import merge_method_by_display_name
from services.merge_methods.no_merge_constants import NO_MERGE_KEY
from services.advanced_porous_registry import ADVANCED_POROUS_MODES
from services.model_entities import GeneratedModel
from services.import_geometry import ImportedGeometry
from services.mesh_spacing import normalized_mesh_spacing
from services.region_project_domain import (
    DEFAULT_STRUCTURE_BY_FAMILY,
    RegionProject,
    RegionRecipe,
    TransitionRecipe,
)
from services.region_project_repository import (
    normalize_merge_method_name,
)
from services.region_geometry_loader import load_region_geometry
from services.region_project_mesh import (
    _generate_model,
    _pv,
)

_log = logging.getLogger(__name__)

POROUS_MODE_BY_STRUCTURE = {
    "Voronoi Cell": "Voronoi Cell",
    "Advanced Voronoi": "Advanced Voronoi",
    "Stochastic Foam": "Stochastic Foam",
    **{mode: mode for mode in ADVANCED_POROUS_MODES},
}

def _region_index_vertex_field(vertices_parts: list[np.ndarray]) -> np.ndarray:
    if not vertices_parts:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(
        [
            np.full(len(vertices), float(index + 1), dtype=np.float32)
            for index, vertices in enumerate(vertices_parts)
        ]
    ).astype(np.float32, copy=False)

def _field_has_variation(field: Any, eps: float = 1e-9) -> bool:
    if not isinstance(field, np.ndarray) or field.size == 0:
        return False
    finite = field[np.isfinite(field)]
    if finite.size == 0:
        return False
    return float(np.max(finite) - np.min(finite)) > eps

def _aggregate_model_stats(stats_parts: list[MeshStats], vertices: np.ndarray) -> MeshStats:
    surface_area = float(sum(float(getattr(stats, "surface_area", 0.0) or 0.0) for stats in stats_parts))
    solid_volume = float(sum(float(getattr(stats, "solid_volume", 0.0) or 0.0) for stats in stats_parts))
    vertices = np.asarray(vertices, dtype=np.float32)
    bbox_volume = 0.0
    if vertices.size:
        spans = np.ptp(vertices, axis=0)
        bbox_volume = float(np.prod(np.maximum(spans, 0.0)))
    if bbox_volume > 1e-12:
        relative_density = max(0.0, min(1.0, solid_volume / bbox_volume))
    else:
        relative_density = 1.0 if solid_volume > 0.0 else 0.0
    return MeshStats(
        relative_density=relative_density,
        porosity=max(0.0, min(1.0, 1.0 - relative_density)),
        solid_volume=solid_volume,
        surface_area=surface_area,
    )

def _mesh_stats_from_vertices_faces(vertices: np.ndarray, faces: np.ndarray) -> MeshStats:
    vertices = np.asarray(vertices, dtype=np.float32)
    faces = np.asarray(faces, dtype=np.int32)
    if len(vertices) == 0 or len(faces) == 0:
        return MeshStats(relative_density=0.0, porosity=1.0, solid_volume=0.0, surface_area=0.0)
    try:
        padded = np.column_stack((np.full(len(faces), 3, dtype=np.int32), faces)).ravel()
        mesh: Any = _pv().PolyData(vertices, padded).triangulate().clean()
        surface_area = float(mesh.area)
        solid_volume = abs(float(mesh.volume))
    except Exception:
        surface_area = 0.0
        solid_volume = 0.0
    return _aggregate_model_stats(
        [MeshStats(relative_density=0.0, porosity=1.0, solid_volume=solid_volume, surface_area=surface_area)],
        vertices,
    )

def _region_density_vertex_field(project: RegionProject, vertices_parts: list[np.ndarray]) -> np.ndarray:
    values_parts = [
        np.full(len(vertices), float(recipe.density), dtype=np.float32)
        for recipe, vertices in zip(project.regions, vertices_parts)
    ]
    return (
        np.concatenate(values_parts).astype(np.float32, copy=False)
        if values_parts
        else np.zeros(0, dtype=np.float32)
    )

def _model_visualization_values_for_vertices(model: GeneratedModel, vertices: np.ndarray) -> np.ndarray:
    vertices = np.asarray(vertices, dtype=np.float32)
    field = getattr(model, "visualization_field", None)
    if isinstance(field, np.ndarray):
        values = np.asarray(field, dtype=np.float32)
        if values.ndim == 1 and len(values) == len(vertices):
            return values.astype(np.float32, copy=False)
        if values.ndim == 3:
            return _sample_model_field_on_vertices(model, values, vertices)
    return np.full(len(vertices), np.nan, dtype=np.float32)

def _sample_model_field_on_vertices(model: GeneratedModel, field: np.ndarray, vertices: np.ndarray) -> np.ndarray:
    grid_min = np.asarray(getattr(model, "grid_min", (0.0, 0.0, 0.0)), dtype=np.float32)
    grid_max = np.asarray(getattr(model, "grid_max", (1.0, 1.0, 1.0)), dtype=np.float32)
    return sample_volume_field(field, vertices, grid_min, grid_max)

def _points_inside_model(points: np.ndarray, model: GeneratedModel) -> np.ndarray | None:
    points = np.asarray(points, dtype=np.float32)
    vertices = np.asarray(model.vertices, dtype=np.float32)
    faces = np.asarray(model.faces, dtype=np.int32)
    if len(points) == 0 or len(vertices) == 0 or len(faces) == 0:
        return None
    try:
        padded_faces = np.column_stack((np.full(len(faces), 3, dtype=np.int32), faces)).ravel()
        surface: Any = _pv().PolyData(vertices, padded_faces).triangulate().clean()
        if surface.n_points <= 0 or surface.n_cells <= 0:
            return None
        probe = _pv().PolyData(points)
        if hasattr(probe, "select_interior_points"):
            enclosed = probe.select_interior_points(surface, check_surface=False)
            selected = enclosed.point_data.get("selected_points")
        else:
            enclosed = probe.select_enclosed_points(surface, tolerance=1e-5, check_surface=False)
            selected = enclosed.point_data.get("SelectedPoints")
        if selected is None:
            return None
        return np.asarray(selected, dtype=bool)
    except Exception:
        return None

def _contact_axis(left_model: GeneratedModel, right_model: GeneratedModel) -> np.ndarray | None:
    if getattr(left_model,"mesh_chunks",()) or getattr(right_model,"mesh_chunks",()):
        return _chunked_contact_axis(left_model,right_model)
    left_vertices = np.asarray(left_model.vertices, dtype=np.float32)
    right_vertices = np.asarray(right_model.vertices, dtype=np.float32)
    if left_vertices.size == 0 or right_vertices.size == 0:
        return None

    left_faces = np.asarray(left_model.faces, dtype=np.int32)
    right_faces = np.asarray(right_model.faces, dtype=np.int32)
    contact_points = _axis_aligned_contact_points(left_vertices, right_vertices)
    if contact_points is None:
        p_left, p_right = _closest_surface_points(left_vertices, left_faces, right_vertices, right_faces)
    else:
        p_left, p_right = contact_points
    direction = np.asarray(p_right - p_left, dtype=np.float32)
    distance = float(np.linalg.norm(direction))
    if distance <= 1e-6:
        left_center = np.mean(left_vertices, axis=0)
        right_center = np.mean(right_vertices, axis=0)
        direction = np.asarray(right_center - left_center, dtype=np.float32)
        distance = float(np.linalg.norm(direction))
    if distance <= 1e-6:
        direction = np.array([1.0, 0.0, 0.0], dtype=np.float32)
        distance = 1.0
    return direction / max(distance, 1e-6)

def _penetrating_region_selection(
    transition: TransitionRecipe,
    left_model: GeneratedModel,
    right_model: GeneratedModel,
) -> str:
    params = getattr(transition, "parameters", {}) or {}
    selection = str(params.get("penetrating_region", "auto_small")).strip().lower()
    if selection in {"left", transition.left.lower()}:
        return "left"
    if selection in {"right", transition.right.lower()}:
        return "right"
    if selection == "both":
        return "both"
    left_volume = _model_bbox_volume(left_model)
    right_volume = _model_bbox_volume(right_model)
    return "left" if left_volume <= right_volume else "right"

def _model_bbox_volume(model: GeneratedModel) -> float:
    if getattr(model,"mesh_chunks",()):
        from services.model_mesh_parts import model_mesh_bounds

        lower,upper=model_mesh_bounds(model)
        return float(np.prod(np.maximum(upper-lower,1e-6)))
    vertices = np.asarray(model.vertices, dtype=np.float32)
    if vertices.size == 0:
        return 0.0
    spans = np.maximum(np.max(vertices, axis=0) - np.min(vertices, axis=0), 1e-6)
    return float(np.prod(spans))


def _chunked_contact_axis(left,right):
    from services.model_mesh_parts import iter_model_mesh_parts,model_mesh_bounds

    best=np.inf
    direction=None
    for a in iter_model_mesh_parts(left):
        if not len(a.faces):
            continue
        lo,hi=a.vertices.min(axis=0),a.vertices.max(axis=0)
        for b in iter_model_mesh_parts(right):
            if not len(b.faces):
                continue
            blo,bhi=b.vertices.min(axis=0),b.vertices.max(axis=0)
            gap=np.maximum(np.maximum(lo-bhi,blo-hi),0)
            if np.linalg.norm(gap)>best:
                continue
            pa,pb=_closest_surface_points(a.vertices,a.faces,b.vertices,b.faces)
            delta=np.asarray(pb-pa,np.float64)
            distance=float(np.linalg.norm(delta))
            if distance<best:
                best=distance
                direction=delta
            if best<=1e-6:
                break
        if best<=1e-6:
            break
    if direction is None or best<=1e-6:
        a=model_mesh_bounds(left)
        b=model_mesh_bounds(right)
        direction=(b[0]+b[1]-a[0]-a[1])*.5
        best=float(np.linalg.norm(direction))
    if best<=1e-6:
        return np.array([1.,0.,0.],np.float32)
    return np.asarray(direction/best,np.float32)

def _penetrate_model_vertices(
    model: GeneratedModel,
    axis: np.ndarray,
    tolerance: float,
    method_key: str,
    params: dict[str, Any],
    *,
    positive_side: bool,
    _projection_bounds=None,
) -> None:
    if method_key == NO_MERGE_KEY:
        return
    if getattr(model,"mesh_chunks",()):
        from dataclasses import replace
        from services.disk_mesh_chunks import DiskMeshChunks
        from services.mesh_chunk import MeshChunk

        axis=np.asarray(axis,np.float32)
        axis=axis/max(float(np.linalg.norm(axis)),1e-6)
        low,high=np.inf,-np.inf
        for part in model.mesh_chunks:
            if len(part.vertices):
                projection=part.vertices@axis
                low=min(low,float(projection.min()))
                high=max(high,float(projection.max()))
        chunks=DiskMeshChunks()
        try:
            for part in model.mesh_chunks:
                local=replace(model,vertices=part.vertices,faces=part.faces,mesh_chunks=())
                _penetrate_model_vertices(local,axis,tolerance,method_key,params,
                                          positive_side=positive_side,_projection_bounds=(low,high))
                chunks.append(MeshChunk(local.vertices,local.faces))
            model.mesh_chunks=chunks
        except BaseException:
            chunks.close()
            raise
        return
    vertices = np.asarray(model.vertices, dtype=np.float32)
    if vertices.size == 0:
        return
    axis = np.asarray(axis, dtype=np.float32)
    axis = axis / max(float(np.linalg.norm(axis)), 1e-6)
    projections = vertices @ axis
    minimum,maximum=(float(np.min(projections)),float(np.max(projections))) if _projection_bounds is None else _projection_bounds
    span = maximum-minimum
    if span <= 1e-6:
        return
    band, strength, center_shift, profile_power = _penetration_profile_settings(method_key, params, span, tolerance)
    if positive_side:
        distance_from_contact_side = maximum - projections - center_shift
        direction = axis
    else:
        distance_from_contact_side = projections - minimum - center_shift
        direction = -axis
    t = np.clip(1.0 - (distance_from_contact_side / max(band, 1e-6)), 0.0, 1.0)
    weights = _penetration_weights(t, method_key, params, profile_power)
    if not np.any(weights > 0.0):
        return
    model.vertices = (vertices + (weights[:, None] * float(tolerance) * strength * direction)).astype(np.float32, copy=False)

def _penetration_profile_settings(
    method_key: str,
    params: dict[str, Any],
    span: float,
    tolerance: float,
) -> tuple[float, float, float, float]:
    blend_width = float(params.get("blend_width", 0.12) or 0.12)
    blend_width = max(0.01, min(0.9, blend_width))
    band = max(float(tolerance) * 2.0, float(span) * blend_width)
    strength = float(params.get("blend_strength", params.get("smoothness", params.get("strength", 1.0))) or 1.0)
    strength = max(0.05, min(2.0, strength))
    profile_power = max(0.2, min(4.0, float(params.get("profile_power", 1.0) or 1.0)))
    center_shift = max(-0.45, min(0.45, float(params.get("center_shift", 0.0) or 0.0))) * float(span)

    if method_key == "iq_smin":
        band *= 1.0 + max(0.0, min(1.0, float(params.get("smoothing_k", 0.12) or 0.12))) * 1.5
    elif method_key == "gaussian_local":
        sigma = max(0.03, min(1.0, float(params.get("sigma", 0.18) or 0.18)))
        band = max(band, float(span) * sigma)
    elif method_key == "threshold_grading":
        scale = 0.5 * (float(params.get("start_scale", 1.0) or 1.0) + float(params.get("end_scale", 1.0) or 1.0))
        strength *= max(0.2, min(2.0, scale))
    elif method_key == "intersection":
        strength *= 0.55
        band *= 0.6
    elif method_key == "difference":
        strength *= 0.35
        band *= 0.45
    elif method_key == "masking_partition":
        band *= 0.35
    return float(band), float(strength), float(center_shift), float(profile_power)

def _penetration_weights(t: np.ndarray, method_key: str, params: dict[str, Any], profile_power: float) -> np.ndarray:
    t = np.clip(t.astype(np.float32, copy=False), 0.0, 1.0)
    if method_key == "lerp":
        weights = t
    elif method_key == "periodic":
        amplitude = max(0.0, min(1.0, float(params.get("amplitude", 1.0) or 1.0)))
        frequency = max(0.5, min(12.0, float(params.get("frequency", 3.0) or 3.0)))
        phase = np.radians(float(params.get("phase", 0.0) or 0.0))
        base = t * t * (3.0 - 2.0 * t)
        weights = base * (1.0 + 0.18 * amplitude * np.sin(2.0 * np.pi * frequency * t + phase))
    elif method_key == "gaussian_local":
        sigma = max(0.03, min(1.0, float(params.get("sigma", 0.18) or 0.18)))
        weights = np.exp(-0.5 * ((1.0 - t) / sigma) ** 2)
    elif method_key == "threshold_grading":
        start_scale = max(0.2, min(3.0, float(params.get("start_scale", 1.0) or 1.0)))
        end_scale = max(0.2, min(3.0, float(params.get("end_scale", 1.0) or 1.0)))
        smooth = t * t * (3.0 - 2.0 * t)
        weights = smooth * ((1.0 - smooth) * start_scale + smooth * end_scale)
    else:
        weights = t * t * t * (t * (t * 6.0 - 15.0) + 10.0)
    weights = np.power(np.clip(weights, 0.0, 1.0), 1.0 / max(float(profile_power), 1e-6))
    return np.clip(weights, 0.0, 1.0).astype(np.float32, copy=False)

def _axis_aligned_contact_points(
    left_vertices: np.ndarray,
    right_vertices: np.ndarray,
) -> tuple[np.ndarray, np.ndarray] | None:
    left_min = np.min(left_vertices, axis=0)
    left_max = np.max(left_vertices, axis=0)
    right_min = np.min(right_vertices, axis=0)
    right_max = np.max(right_vertices, axis=0)
    gaps = np.zeros(3, dtype=np.float32)
    left_before = np.zeros(3, dtype=bool)
    for axis_index in range(3):
        if left_max[axis_index] <= right_min[axis_index]:
            gaps[axis_index] = right_min[axis_index] - left_max[axis_index]
            left_before[axis_index] = True
        elif right_max[axis_index] <= left_min[axis_index]:
            gaps[axis_index] = left_min[axis_index] - right_max[axis_index]
            left_before[axis_index] = False
        else:
            gaps[axis_index] = 0.0
    contact_axis = int(np.argmax(gaps))
    overlap_axes = [axis_index for axis_index in range(3) if axis_index != contact_axis and max(left_min[axis_index], right_min[axis_index]) <= min(left_max[axis_index], right_max[axis_index])]
    if len(overlap_axes) < 2:
        return None

    p_left = np.zeros(3, dtype=np.float32)
    p_right = np.zeros(3, dtype=np.float32)
    if left_before[contact_axis] or left_max[contact_axis] <= right_min[contact_axis]:
        p_left[contact_axis] = left_max[contact_axis]
        p_right[contact_axis] = right_min[contact_axis]
    else:
        p_left[contact_axis] = left_min[contact_axis]
        p_right[contact_axis] = right_max[contact_axis]
    for axis_index in range(3):
        if axis_index == contact_axis:
            continue
        overlap_min = max(left_min[axis_index], right_min[axis_index])
        overlap_max = min(left_max[axis_index], right_max[axis_index])
        center = 0.5 * (overlap_min + overlap_max)
        p_left[axis_index] = center
        p_right[axis_index] = center
    return p_left, p_right

def _closest_surface_points(
    left_vertices: np.ndarray,
    left_faces: np.ndarray,
    right_vertices: np.ndarray,
    right_faces: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    max_samples = 12_000
    left_sample = _sample_surface_points(left_vertices, left_faces, max_samples)
    right_sample = _sample_surface_points(right_vertices, right_faces, max_samples)
    try:
        from scipy.spatial import cKDTree

        tree = cKDTree(right_sample)
        distances, indices = tree.query(left_sample, k=1)
        best = int(np.argmin(distances))
        nearest_indices = np.asarray(indices).reshape(-1)
        return left_sample[best], right_sample[int(nearest_indices[best])]
    except Exception:
        best_left = left_sample[0]
        best_right = right_sample[0]
        best_dist = float("inf")
        chunk = 1024
        for start in range(0, len(left_sample), chunk):
            block = left_sample[start:start + chunk]
            deltas = block[:, None, :] - right_sample[None, :, :]
            d2 = np.einsum("ijk,ijk->ij", deltas, deltas)
            flat = int(np.argmin(d2))
            row, col = divmod(flat, d2.shape[1])
            value = float(d2[row, col])
            if value < best_dist:
                best_dist = value
                best_left = block[row]
                best_right = right_sample[col]
        return best_left, best_right

def _sample_surface_points(vertices: np.ndarray, faces: np.ndarray, max_samples: int) -> np.ndarray:
    points = [vertices]
    if faces.size:
        valid_faces = faces[np.all((faces >= 0) & (faces < len(vertices)), axis=1)]
        if len(valid_faces):
            triangles = vertices[valid_faces]
            points.append(np.mean(triangles, axis=1))
            points.append((triangles[:, 0, :] + triangles[:, 1, :]) * 0.5)
            points.append((triangles[:, 1, :] + triangles[:, 2, :]) * 0.5)
            points.append((triangles[:, 2, :] + triangles[:, 0, :]) * 0.5)
    sample = np.vstack(points).astype(np.float32, copy=False)
    if len(sample) <= max_samples:
        return sample
    indices = np.linspace(0, len(sample) - 1, max_samples, dtype=np.int64)
    return sample[indices]

def _should_generate_merged_region_project(project: RegionProject) -> bool:
    # CAD imports are real mesh regions, not a synthetic cuboid split along one
    # axis. The old implicit Hybrid path combines all imported surfaces into one
    # boundary; contact faces and open STL seams can then become false internal
    # clipping planes, which looks like material has been cut out. Keep CAD
    # generation region-local until the contact graph has a real boolean/voxel
    # merge implementation.
    return False

def _region_contact_tolerance(project: RegionProject, region_name: str) -> float:
    tolerances = [
        float(getattr(transition, "contact_tolerance", project.contact_tolerance))
        for transition in getattr(project, "transitions", [])
        if transition.left == region_name or transition.right == region_name
    ]
    if not tolerances:
        return 0.0
    return max(max(tolerances), 0.0)

def _combined_imported_geometry(project: RegionProject) -> tuple[ImportedGeometry, np.ndarray, np.ndarray]:
    meshes = [load_region_geometry(recipe).mesh for recipe in project.regions]
    combined = _pv().MultiBlock(meshes).combine().extract_surface(algorithm="dataset_surface").triangulate().clean()
    if combined.n_points == 0:
        raise ValueError("Combined region geometry is empty.")
    bounds = np.array(combined.bounds, dtype=float)
    mins = np.array([bounds[0], bounds[2], bounds[4]], dtype=np.float32)
    maxs = np.array([bounds[1], bounds[3], bounds[5]], dtype=np.float32)
    shifted = combined.copy(deep=True)
    shifted.points = np.asarray(shifted.points, dtype=np.float32) - mins
    geometry = ImportedGeometry(path="region_project", name="Region Project Boundary", mesh=shifted)
    return geometry, mins, np.maximum(maxs - mins, 1e-6)

def _structure_from_recipe(recipe: RegionRecipe) -> dict[str, Any]:
    family = recipe.family.lower()
    structure = recipe.structure or DEFAULT_STRUCTURE_BY_FAMILY.get(family, DEFAULT_TPMS_ITEM)
    data = {
        "name": recipe.name,
        "family": family,
        "tpms": structure,
        "cell": float(recipe.cell),
        "density": float(recipe.density),
        "custom_enabled": False,
        "custom_equation": "",
        "color": recipe.color,
        "transparent": bool(getattr(recipe, "transparent", False)),
        "hidden": bool(getattr(recipe, "hidden", False)),
        "invisibility": _recipe_invisibility(recipe),
    }
    data.update(recipe.parameters or {})
    return data

def _recipe_invisibility(recipe: RegionRecipe) -> int:
    value = int(max(0, min(100, int(getattr(recipe, "invisibility", 0)))))
    if value > 0:
        return value
    if bool(getattr(recipe, "hidden", False)):
        return 100
    if bool(getattr(recipe, "transparent", False)):
        return 70
    return 0

def _merge_axis_from_regions(project: RegionProject) -> str:
    centers = []
    for recipe in project.regions:
        geom = load_region_geometry(recipe)
        bounds = np.array(geom.mesh.bounds, dtype=float)
        centers.append(np.array([
            (bounds[0] + bounds[1]) * 0.5,
            (bounds[2] + bounds[3]) * 0.5,
            (bounds[4] + bounds[5]) * 0.5,
        ]))
    if len(centers) < 2:
        return "X"
    delta = np.abs(centers[-1] - centers[0])
    return ["X", "Y", "Z"][int(np.argmax(delta))]

def _merge_boundaries_from_regions(project: RegionProject, axis: str, origin: np.ndarray, extents: np.ndarray) -> list[float]:
    axis_index = {"X": 0, "Y": 1, "Z": 2}[axis]
    regions_by_name = {region.name: region for region in project.regions}
    boundaries: list[float] = []
    for index, transition in enumerate(project.transitions):
        left = regions_by_name.get(transition.left)
        right = regions_by_name.get(transition.right)
        if left is None or right is None:
            left = project.regions[index]
            right = project.regions[index + 1]
        left_bounds = np.array(load_region_geometry(left).mesh.bounds, dtype=float)
        right_bounds = np.array(load_region_geometry(right).mesh.bounds, dtype=float)
        left_minmax = [
            (left_bounds[0], left_bounds[1]),
            (left_bounds[2], left_bounds[3]),
            (left_bounds[4], left_bounds[5]),
        ][axis_index]
        right_minmax = [
            (right_bounds[0], right_bounds[1]),
            (right_bounds[2], right_bounds[3]),
            (right_bounds[4], right_bounds[5]),
        ][axis_index]
        if left_minmax[0] <= right_minmax[0]:
            contact = (left_minmax[1] + right_minmax[0]) * 0.5
        else:
            contact = (right_minmax[1] + left_minmax[0]) * 0.5
        normalized = (float(contact) - float(origin[axis_index])) / max(float(extents[axis_index]), 1e-9)
        boundaries.append(float(np.clip(normalized, 0.0, 1.0)))
    return boundaries

def _merge_region_from_transition(transition: TransitionRecipe, axis_length: float) -> dict[str, Any]:
    method = merge_method_by_display_name(normalize_merge_method_name(transition.method))
    params = method.default_parameters()
    params.update(transition.parameters or {})
    tolerance_width = max(float(getattr(transition, "contact_tolerance", 0.0)) / max(float(axis_length), 1e-6), 0.0)
    if "blend_width" in params:
        if not transition.parameters or "blend_width" not in transition.parameters:
            params["blend_width"] = max(float(transition.width) / max(float(axis_length), 1e-6), 0.01)
        params["blend_width"] = max(float(params["blend_width"]), tolerance_width)
    if "center_shift" in params:
        if not transition.parameters or "center_shift" not in transition.parameters:
            params["center_shift"] = float(transition.center_shift)
    if "profile_power" in params:
        if not transition.parameters or "profile_power" not in transition.parameters:
            params["profile_power"] = float(transition.profile_power)
    if "smoothness" in params:
        if not transition.parameters or "smoothness" not in transition.parameters:
            params["smoothness"] = float(transition.strength)
    if "blend_strength" in params:
        if not transition.parameters or "blend_strength" not in transition.parameters:
            params["blend_strength"] = float(transition.strength)
    return {"method": method.key, "parameters": params, "blend_width": params.get("blend_width", 0.18)}

def generate_merged_region_project(project: RegionProject, preview: bool = False, force_large_grid: bool = False) -> GeneratedModel:
    imported_geometry, origin, extents = _combined_imported_geometry(project)
    axis = _merge_axis_from_regions(project)
    axis_index = {"X": 0, "Y": 1, "Z": 2}[axis]
    merge_boundaries = _merge_boundaries_from_regions(project, axis, origin, extents)
    mesh = min(normalized_mesh_spacing(region.mesh) for region in project.regions)
    values: dict[str, Any] = {
        "length": float(extents[0]),
        "width": float(extents[1]),
        "height": float(extents[2]),
        "mesh": mesh,
        "cell": float(project.regions[0].cell),
        "density": float(project.regions[0].density),
        "tpms": project.regions[0].structure,
        "boundary": imported_geometry.name,
        "radius": 1.0,
        "lattice_family": "tpms",
        "imported_geometry": imported_geometry,
        "boundary_padding": 0.0,
        "sandwich_enabled": False,
        "structures": [_structure_from_recipe(region) for region in project.regions],
        "merge_regions": [
            {
                **_merge_region_from_transition(transition, float(extents[axis_index])),
                "boundaries": merge_boundaries,
            }
            for transition in project.transitions
        ],
        "merge_axis": axis,
    }

    from services.progressive_generation import progressive_mesh_transform

    with progressive_mesh_transform(lambda vertices: vertices + origin):
        model = _generate_model("Hybrid", values, mesh_pts_override=None, point_budget=None)
    from services.model_mesh_parts import translate_model_mesh

    translate_model_mesh(model,origin)
    model.title = "Region Designer Merge"
    model.description = " | ".join(
        f"{region.name}={region.family}:{region.structure}" for region in project.regions
    ) + f" | Merge axis={axis}"
    model.overlay_info = {
        "mode": "region_merge",
        "axis": axis,
        "boundaries": [
            float(origin[axis_index] + float(extents[axis_index]) * boundary)
            for boundary in merge_boundaries
        ],
        "regions": [
            {
                "name": region.name,
                "family": region.family,
                "structure": region.structure,
                "color": region.color,
                "transparent": bool(getattr(region, "transparent", False)),
                "hidden": bool(getattr(region, "hidden", False)),
                "invisibility": _recipe_invisibility(region),
            }
            for region in project.regions
        ],
    }
    return model

def _triangulated_polydata(vertices: np.ndarray, faces: np.ndarray) -> Any:
    return _triangulated_polydata_from_mesh(_pv().PolyData(vertices, faces))

def _triangulated_polydata_from_mesh(mesh: Any) -> Any:
    surface = mesh.extract_surface(algorithm="dataset_surface").triangulate().clean()
    if not _has_only_triangle_faces(surface):
        surface = surface.extract_surface(algorithm="dataset_surface").triangulate().clean()
    return surface

def _has_only_triangle_faces(mesh: Any) -> bool:
    raw_faces = np.asarray(mesh.faces, dtype=np.int64)
    if raw_faces.size == 0 or raw_faces.size % 4 != 0:
        return False
    return bool(np.all(raw_faces.reshape(-1, 4)[:, 0] == 3))
