from __future__ import annotations

import logging
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np

from core.analysis import MeshStats
from services.advanced_porous_generators import ADVANCED_POROUS_MODES
from services.model_entities import GeneratedModel
from services.model_generation_result import generate_model_result
from services.mesh_spacing import normalized_mesh_spacing
from services.model_service_constants import DEFAULT_FIELD_THICKNESS_MM, FIELD_THICKNESS_KEY, THICKNESS_CONTROL_MODE_KEY
from services.cad_region_mapping import normalized_preserved_shell_thickness
from services.result import Result
from services.region_surface_cache import cached_region_surface
from services.region_project_domain import (
    CAD_FULL_GENERATE_MAX_POINTS,
    DEFAULT_STRUCTURE_BY_FAMILY,
    RegionProject,
    RegionRecipe,
)

_log = logging.getLogger(__name__)

POROUS_MODE_BY_STRUCTURE = {
    "Voronoi Cell": "Voronoi Cell",
    "Advanced Voronoi": "Advanced Voronoi",
    "Stochastic Foam": "Stochastic Foam",
    **{mode: mode for mode in ADVANCED_POROUS_MODES},
}

def _pv():
    import pyvista as pv

    return pv

def _float3(values: Any) -> tuple[float, float, float]:
    array = np.asarray(values, dtype=float).reshape(-1)
    return (float(array[0]), float(array[1]), float(array[2]))

def _surface_arrays(mesh: Any) -> tuple[np.ndarray, np.ndarray]:
    surface: Any = cached_region_surface(mesh)
    vertices = np.asarray(surface.points, dtype=np.float32)
    faces = np.asarray(surface.faces, dtype=np.int32).reshape(-1, 4)[:, 1:4]
    return vertices, faces

def _surface_stats(mesh: Any) -> MeshStats:
    surface = cached_region_surface(mesh)
    surface_area = float(getattr(surface, "area", 0.0) or 0.0)
    solid_volume = abs(float(getattr(surface, "volume", 0.0) or 0.0))
    return MeshStats(1.0, 0.0, solid_volume, surface_area)

def _solid_region_model(recipe: RegionRecipe, imported_geometry: Any, mins: np.ndarray, maxs: np.ndarray) -> GeneratedModel:
    mesh: Any = imported_geometry.mesh
    vertices, faces = _surface_arrays(mesh)
    return GeneratedModel(
        vertices=vertices,
        faces=faces,
        stats=_surface_stats(mesh),
        thickness_field=0.0,
        visualization_field=None,
        visualization_label="Regions",
        title=recipe.name,
        description=f"{recipe.family}:Solid | original mesh",
        profile={"solid": 1.0, "section_cap_solid": 1.0},
        grid_min=_float3(mins),
        grid_max=_float3(maxs),
        grid_shape=(1, 1, 1),
    )

def _load_imported_geometry(path: str):
    from services.import_geometry import load_imported_geometry

    return load_imported_geometry(path)

def _scaled_imported_geometry(recipe: RegionRecipe):
    geometry = _load_imported_geometry(recipe.input)
    scale = float(getattr(recipe, "input_unit_scale", 1.0) or 1.0)
    if abs(scale - 1.0) <= 1e-12:
        return geometry
    mesh = geometry.mesh.copy(deep=True)
    mesh.points = np.asarray(mesh.points, dtype=np.float32) * scale
    return type(geometry)(path=geometry.path, name=geometry.name, mesh=mesh)

def _generate_model(*args: Any, **kwargs: Any) -> Any:
    result: Result[object] = generate_model_result(*args, **kwargs)
    if not result.is_success:
        raise RuntimeError(f"Region project generation failed: {result.error}")
    return result.value

def _region_point_budget(recipe: RegionRecipe, preview: bool, force_large_grid: bool = False) -> int | None:
    if force_large_grid:
        return None
    if not preview:
        return CAD_FULL_GENERATE_MAX_POINTS
    return int(getattr(recipe, "point_budget", 1_200_000) or 1_200_000)

def _requested_region_points(extents: np.ndarray, mesh_spacing: float) -> int:
    counts = np.maximum(np.round(np.asarray(extents, dtype=float) / max(float(mesh_spacing), 1e-9)), 8).astype(np.int64)
    return int(np.prod(counts, dtype=np.int64))

def _raise_if_full_region_grid_too_large(recipe: RegionRecipe, extents: np.ndarray, preview: bool) -> None:
    if preview:
        return
    mesh_spacing = normalized_mesh_spacing(recipe.mesh)
    requested_points = _requested_region_points(extents, mesh_spacing)
    if requested_points <= CAD_FULL_GENERATE_MAX_POINTS:
        return
    raise ValueError(
        "CAD full generate grid is too large: "
        f"{requested_points:,} points requested. "
        f"Use Mesh >= {_recommended_mesh_spacing(extents):.4g} mm for this import."
    )

def _recommended_mesh_spacing(extents: np.ndarray) -> float:
    volume = max(float(np.prod(np.maximum(np.asarray(extents, dtype=float), 1e-9))), 1e-9)
    return (volume / float(CAD_FULL_GENERATE_MAX_POINTS)) ** (1.0 / 3.0)

def mesh_region_diagnostics(path: str) -> dict[str, Any]:
    mesh = _load_imported_geometry(path).mesh
    surface: Any = cached_region_surface(mesh)
    face_count = int(surface.n_cells)
    point_count = int(surface.n_points)
    open_edges = int(getattr(surface, "n_open_edges", 0))
    nonmanifold_edges = _nonmanifold_edge_count(surface)
    split_count = len(_split_nonmanifold_face_components(surface))
    connected = surface.connectivity()
    connected_count = 1
    if "RegionId" in connected.cell_data:
        connected_count = int(len(np.unique(np.asarray(connected.cell_data["RegionId"], dtype=np.int32))))
    return {
        "faces": face_count,
        "points": point_count,
        "open_edges": open_edges,
        "nonmanifold_edges": nonmanifold_edges,
        "connected_components": connected_count,
        "split_components": split_count,
        "closed": open_edges == 0 and nonmanifold_edges == 0,
    }

def create_project_from_stl_paths(paths: list[str], output: str | None = None, start_index: int = 1) -> RegionProject:
    regions: list[RegionRecipe] = []
    for path in paths:
        regions.extend(_regions_from_mesh_path(path, start_index=start_index + len(regions)))
    return RegionProject(regions=regions, transitions=[], output=output)

def split_region_recipe(recipe: RegionRecipe, *, start_index: int = 1) -> list[RegionRecipe]:
    source = Path(recipe.input)
    mesh = _load_imported_geometry(str(source)).mesh
    components = _split_connected_components(mesh)
    if len(components) <= 1:
        return [recipe]

    output_dir = source.with_name(f"{source.stem}_ald_split")
    output_dir.mkdir(parents=True, exist_ok=True)
    regions: list[RegionRecipe] = []
    for offset, component in enumerate(components, start=0):
        region_number = start_index + offset
        component_path = output_dir / f"{source.stem}_split_{region_number:02d}.stl"
        component.save(str(component_path), binary=True)
        clone = replace(recipe)
        suffix = chr(65 + offset) if offset < 26 else str(offset + 1)
        clone.name = f"{recipe.name}{suffix}"
        clone.input = str(component_path)
        regions.append(clone)
    return regions

def _regions_from_mesh_path(path: str, *, start_index: int = 1) -> list[RegionRecipe]:
    source = Path(path)
    mesh = _load_imported_geometry(str(source)).mesh
    components = _split_connected_components(mesh)
    if len(components) <= 1:
        return [RegionRecipe(name=f"R{start_index}", input=str(source))]

    output_dir = source.with_name(f"{source.stem}_ald_regions")
    output_dir.mkdir(parents=True, exist_ok=True)
    regions: list[RegionRecipe] = []
    for offset, component in enumerate(components, start=0):
        region_number = start_index + offset
        component_path = output_dir / f"{source.stem}_region_{region_number:02d}.stl"
        component.save(str(component_path), binary=True)
        regions.append(
            RegionRecipe(
                name=f"R{region_number}",
                input=str(component_path),
            )
        )
    return regions

def _split_connected_components(mesh: Any) -> list[Any]:
    try:
        components = _split_nonmanifold_face_components(mesh)
    except Exception:
        return [mesh]
    components.sort(key=lambda item: item.n_cells, reverse=True)
    if not _components_are_spatially_separate(components):
        return [mesh]
    return components or [mesh]

def _split_nonmanifold_face_components(mesh: Any) -> list[Any]:
    surface = cached_region_surface(mesh)
    faces_raw = np.asarray(surface.faces, dtype=np.int64)
    if faces_raw.size == 0 or faces_raw.size % 4 != 0:
        return [surface]
    faces = faces_raw.reshape(-1, 4)[:, 1:4]
    if len(faces) <= 1:
        return [surface]

    edge_to_faces: dict[tuple[int, int], list[int]] = {}
    for face_index, face in enumerate(faces):
        for left, right in ((face[0], face[1]), (face[1], face[2]), (face[2], face[0])):
            key = (min(int(left), int(right)), max(int(left), int(right)))
            edge_to_faces.setdefault(key, []).append(face_index)

    adjacency: list[set[int]] = [set() for _ in range(len(faces))]
    for owners in edge_to_faces.values():
        if len(owners) != 2:
            continue
        left, right = owners
        adjacency[left].add(right)
        adjacency[right].add(left)

    groups: list[list[int]] = []
    seen: set[int] = set()
    for start in range(len(faces)):
        if start in seen:
            continue
        stack = [start]
        seen.add(start)
        group: list[int] = []
        while stack:
            current = stack.pop()
            group.append(current)
            for neighbor in adjacency[current]:
                if neighbor not in seen:
                    seen.add(neighbor)
                    stack.append(neighbor)
        groups.append(group)

    if len(groups) <= 1:
        return [surface]

    parts: list[Any] = []
    for group in groups:
        part = cached_region_surface(surface.extract_cells(np.asarray(group, dtype=np.int64)))
        if part.n_points > 0 and part.n_cells > 0:
            parts.append(part)
    return parts or [surface]

def _nonmanifold_edge_count(mesh: Any) -> int:
    surface = cached_region_surface(mesh)
    faces_raw = np.asarray(surface.faces, dtype=np.int64)
    if faces_raw.size == 0 or faces_raw.size % 4 != 0:
        return 0
    faces = faces_raw.reshape(-1, 4)[:, 1:4]
    edge_to_faces: dict[tuple[int, int], int] = {}
    for face in faces:
        for left, right in ((face[0], face[1]), (face[1], face[2]), (face[2], face[0])):
            key = (min(int(left), int(right)), max(int(left), int(right)))
            edge_to_faces[key] = edge_to_faces.get(key, 0) + 1
    return sum(1 for owner_count in edge_to_faces.values() if owner_count > 2)

def _components_are_spatially_separate(components: list[Any]) -> bool:
    if len(components) <= 1:
        return False
    boxes = [_bounds_array(component) for component in components]
    combined_min = np.min([box[:, 0] for box in boxes], axis=0)
    combined_max = np.max([box[:, 1] for box in boxes], axis=0)
    combined_span = np.maximum(combined_max - combined_min, 1e-9)
    centers = [np.mean(box, axis=1) for box in boxes]
    volumes = [float(np.prod(np.maximum(box[:, 1] - box[:, 0], 0.0))) for box in boxes]
    combined_volume = float(np.prod(combined_span))

    for index, box in enumerate(boxes):
        span_ratio = np.max((box[:, 1] - box[:, 0]) / combined_span)
        contained_centers = 0
        for other_index, center in enumerate(centers):
            if other_index == index:
                continue
            if np.all(center >= box[:, 0]) and np.all(center <= box[:, 1]):
                contained_centers += 1
        if contained_centers and (span_ratio > 0.70 or volumes[index] > combined_volume * 0.35):
            return False

    for left in range(len(boxes)):
        for right in range(left + 1, len(boxes)):
            overlap = np.maximum(
                np.minimum(boxes[left][:, 1], boxes[right][:, 1]) - np.maximum(boxes[left][:, 0], boxes[right][:, 0]),
                0.0,
            )
            overlap_volume = float(np.prod(overlap))
            smaller = max(min(volumes[left], volumes[right]), 1e-9)
            if overlap_volume / smaller > 0.15:
                return False
    return True

def _bounds_array(mesh: Any) -> np.ndarray:
    bounds = np.array(mesh.bounds, dtype=float)
    return np.array(
        [
            [bounds[0], bounds[1]],
            [bounds[2], bounds[3]],
            [bounds[4], bounds[5]],
        ],
        dtype=float,
    )

def generate_region_model(recipe: RegionRecipe, preview: bool = False, force_large_grid: bool = False) -> GeneratedModel:
    imported_geometry = _scaled_imported_geometry(recipe)
    bounds = np.array(imported_geometry.mesh.bounds, dtype=float)
    mins = np.array([bounds[0], bounds[2], bounds[4]], dtype=np.float32)
    maxs = np.array([bounds[1], bounds[3], bounds[5]], dtype=np.float32)
    extents = np.maximum(maxs - mins, 1e-6)

    family = recipe.family.lower()
    structure = recipe.structure or DEFAULT_STRUCTURE_BY_FAMILY.get(family, "Gyroid")
    if family == "solid":
        return _solid_region_model(recipe, imported_geometry, mins, maxs)
    mode = POROUS_MODE_BY_STRUCTURE.get(structure, "Normal") if family == "porous" else "Normal"
    values: dict[str, Any] = {
        "length": float(extents[0]),
        "width": float(extents[1]),
        "height": float(extents[2]),
        "mesh": normalized_mesh_spacing(recipe.mesh),
        "cell": float(recipe.cell),
        "density": float(recipe.density),
        THICKNESS_CONTROL_MODE_KEY: str(getattr(recipe, THICKNESS_CONTROL_MODE_KEY, "density")),
        FIELD_THICKNESS_KEY: float(getattr(recipe, FIELD_THICKNESS_KEY, DEFAULT_FIELD_THICKNESS_MM)),
        "tpms": structure,
        "boundary": imported_geometry.name,
        "radius": 1.0,
        "lattice_family": family if family in {"tpms", "lattice", "auxetic"} else "tpms",
        "imported_geometry": imported_geometry,
        "boundary_padding": 0.0,
        "sandwich_enabled": False,
        "cad_preserve_shell_thickness": normalized_preserved_shell_thickness(getattr(recipe, "preserve_shell_thickness", 0.0)),
    }
    if family == "porous":
        values.update({
            "seed_count": 24,
            "random_seed": 42,
            "foam_sigma": 1.6,
            "weight_scale": 0.35,
            "centroidal_iterations": 2,
            "weighted_voronoi": True,
            "centroidal_voronoi": True,
        })
        values.update(recipe.parameters or {})

    model = _generate_model(
        mode,
        values,
        mesh_pts_override=None,
        point_budget=_region_point_budget(recipe, preview, force_large_grid),
        cancel_check=None,
        is_preview=preview,
    )
    model.vertices = np.asarray(model.vertices, dtype=np.float32) + mins
    model.title = recipe.name
    model.description = f"{recipe.family}:{structure} | cell {recipe.cell:g} | density {recipe.density:g}%"
    return model
