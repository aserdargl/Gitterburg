from __future__ import annotations

import json
import copy
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np
import pyvista as pv

from core.analysis import MeshStats
from services.export_stl import export_binary_stl
from services.import_geometry import ImportedGeometry, load_imported_geometry
from services.model_service import GeneratedModel, generate_model
from services.merge_methods import merge_method_by_display_name
from services.advanced_porous_generators import ADVANCED_POROUS_MODES


DEFAULT_STRUCTURE_BY_FAMILY = {
    "solid": "Solid",
    "tpms": "Gyroid",
    "lattice": "BCC",
    "auxetic": "ReEntrant",
    "porous": "Voronoi Cell",
}

SOLIDWORKS_BOUNDARY_PADDING_MM = 0.03

POROUS_MODE_BY_STRUCTURE = {
    "Voronoi Cell": "Voronoi Cell",
    "Advanced Voronoi": "Advanced Voronoi",
    "Stochastic Foam": "Stochastic Foam",
    **{mode: mode for mode in ADVANCED_POROUS_MODES},
}


@dataclass
class RegionRecipe:
    name: str
    input: str
    family: str = "solid"
    structure: str = "Solid"
    cell: float = 5.0
    density: float = 30.0
    mesh: int = 48
    point_budget: int = 1_200_000
    color: str | None = None
    transparent: bool = False
    hidden: bool = False
    invisibility: int = 0
    contact_tolerance: float = SOLIDWORKS_BOUNDARY_PADDING_MM
    parameters: dict[str, Any] = field(default_factory=dict)


@dataclass
class TransitionRecipe:
    left: str
    right: str
    method: str = "Hermite Interpolation / Smoothstep"
    contact_tolerance: float = SOLIDWORKS_BOUNDARY_PADDING_MM
    width: float = 5.0
    strength: float = 1.0
    center_shift: float = 0.0
    profile_power: float = 1.0
    parameters: dict[str, Any] = field(default_factory=dict)


@dataclass
class RegionProject:
    regions: list[RegionRecipe] = field(default_factory=list)
    transitions: list[TransitionRecipe] = field(default_factory=list)
    output: str | None = None
    solidworks: dict[str, Any] | None = None
    contact_tolerance: float = SOLIDWORKS_BOUNDARY_PADDING_MM


def load_region_project(path: str | Path) -> RegionProject:
    raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return region_project_from_dict(raw)


def save_region_project(project: RegionProject, path: str | Path) -> None:
    Path(path).write_text(json.dumps(region_project_to_dict(project), indent=2), encoding="utf-8")


def region_project_from_dict(raw: dict[str, Any]) -> RegionProject:
    regions = []
    for index, item in enumerate(raw.get("regions", []), start=1):
        family = str(item.get("family", "solid")).lower()
        structure = str(item.get("structure") or DEFAULT_STRUCTURE_BY_FAMILY.get(family, "Gyroid"))
        transparent = bool(item.get("transparent", False))
        hidden = bool(item.get("hidden", False))
        regions.append(
            RegionRecipe(
                name=str(item.get("name") or f"Region {index}"),
                input=str(item.get("input") or item.get("path") or ""),
                family=family,
                structure=structure,
                cell=float(item.get("cell", 5.0)),
                density=float(item.get("density", 30.0)),
                mesh=int(item.get("mesh", raw.get("mesh", 48))),
                point_budget=int(item.get("point_budget", raw.get("point_budget", 1_200_000))),
                color=str(item.get("color")) if item.get("color") else None,
                transparent=transparent,
                hidden=hidden,
                invisibility=int(item.get("invisibility", 100 if hidden else (70 if transparent else 0))),
                contact_tolerance=float(item.get("contact_tolerance", raw.get("contact_tolerance", SOLIDWORKS_BOUNDARY_PADDING_MM))),
                parameters=dict(item.get("parameters", {})),
            )
        )

    transitions = [
        TransitionRecipe(
            left=str(item.get("left", "")),
            right=str(item.get("right", "")),
            method=_normalize_merge_method_name(str(item.get("method", "Hermite Interpolation / Smoothstep"))),
            contact_tolerance=float(item.get("contact_tolerance", raw.get("contact_tolerance", SOLIDWORKS_BOUNDARY_PADDING_MM))),
            width=float(item.get("width", 5.0)),
            strength=float(item.get("strength", 1.0)),
            center_shift=float(item.get("center_shift", 0.0)),
            profile_power=float(item.get("profile_power", 1.0)),
            parameters=dict(item.get("parameters", {})),
        )
        for item in raw.get("transitions", [])
    ]
    return RegionProject(
        regions=regions,
        transitions=transitions,
        output=raw.get("output"),
        solidworks=raw.get("solidworks") if isinstance(raw.get("solidworks"), dict) else None,
        contact_tolerance=float(raw.get("contact_tolerance", raw.get("boundary_padding", SOLIDWORKS_BOUNDARY_PADDING_MM))),
    )


def region_project_to_dict(project: RegionProject) -> dict[str, Any]:
    return {
        "regions": [region.__dict__ for region in project.regions],
        "transitions": [transition.__dict__ for transition in project.transitions],
        "output": project.output,
        "solidworks": project.solidworks,
        "contact_tolerance": float(project.contact_tolerance),
    }


def mesh_region_diagnostics(path: str) -> dict[str, Any]:
    mesh = load_imported_geometry(path).mesh
    surface = mesh.extract_surface(algorithm="dataset_surface").triangulate().clean()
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
    mesh = load_imported_geometry(str(source)).mesh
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
    mesh = load_imported_geometry(str(source)).mesh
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


def _split_connected_components(mesh: pv.PolyData) -> list[pv.PolyData]:
    connected = mesh.connectivity()
    if "RegionId" not in connected.cell_data:
        return _split_nonmanifold_face_components(mesh)
    region_ids = np.asarray(connected.cell_data["RegionId"], dtype=np.int32)
    unique_ids = sorted(int(value) for value in np.unique(region_ids))
    components: list[pv.PolyData] = []
    for region_id in unique_ids:
        part = (
            connected.extract_cells(region_ids == region_id)
            .extract_surface(algorithm="dataset_surface")
            .triangulate()
            .clean()
        )
        if part.n_points > 0 and part.n_cells > 0:
            components.extend(_split_nonmanifold_face_components(part))
    components.sort(key=lambda item: item.n_cells, reverse=True)
    if not _components_are_spatially_separate(components):
        return [mesh]
    return components or [mesh]


def _split_nonmanifold_face_components(mesh: pv.PolyData) -> list[pv.PolyData]:
    surface = mesh.extract_surface(algorithm="dataset_surface").triangulate().clean()
    faces_raw = np.asarray(surface.faces, dtype=np.int64)
    if faces_raw.size == 0 or faces_raw.size % 4 != 0:
        return [surface]
    faces = faces_raw.reshape(-1, 4)[:, 1:4]
    if len(faces) <= 1:
        return [surface]

    edge_to_faces: dict[tuple[int, int], list[int]] = {}
    for face_index, face in enumerate(faces):
        for left, right in ((face[0], face[1]), (face[1], face[2]), (face[2], face[0])):
            key = tuple(sorted((int(left), int(right))))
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

    parts: list[pv.PolyData] = []
    for group in groups:
        part = surface.extract_cells(np.asarray(group, dtype=np.int64)).extract_surface(algorithm="dataset_surface").triangulate().clean()
        if part.n_points > 0 and part.n_cells > 0:
            parts.append(part)
    return parts or [surface]


def _nonmanifold_edge_count(mesh: pv.PolyData) -> int:
    surface = mesh.extract_surface(algorithm="dataset_surface").triangulate().clean()
    faces_raw = np.asarray(surface.faces, dtype=np.int64)
    if faces_raw.size == 0 or faces_raw.size % 4 != 0:
        return 0
    faces = faces_raw.reshape(-1, 4)[:, 1:4]
    edge_to_faces: dict[tuple[int, int], int] = {}
    for face in faces:
        for left, right in ((face[0], face[1]), (face[1], face[2]), (face[2], face[0])):
            key = tuple(sorted((int(left), int(right))))
            edge_to_faces[key] = edge_to_faces.get(key, 0) + 1
    return sum(1 for owner_count in edge_to_faces.values() if owner_count > 2)


def _components_are_spatially_separate(components: list[pv.PolyData]) -> bool:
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


def _bounds_array(mesh: pv.PolyData) -> np.ndarray:
    bounds = np.array(mesh.bounds, dtype=float)
    return np.array(
        [
            [bounds[0], bounds[1]],
            [bounds[2], bounds[3]],
            [bounds[4], bounds[5]],
        ],
        dtype=float,
    )


def _normalize_merge_method_name(name: str) -> str:
    aliases = {
        "Smoothstep": "Hermite Interpolation / Smoothstep",
        "Linear": "Linear Interpolation (Lerp)",
        "Sigmoid": "Hermite Interpolation / Smoothstep",
        "R-Function": "R-Function Based Merge",
        "IQ Smooth Min": "Polynomial Smooth Boolean / IQ Smooth Min",
        "Radial": "Gaussian Local Transition",
        "Periodic": "Periodic Oscillatory Blend",
        "Threshold Grading": "Thickness Grading / Threshold Grading",
    }
    return aliases.get(name, name)


def generate_region_model(recipe: RegionRecipe, preview: bool = False) -> GeneratedModel:
    imported_geometry = load_imported_geometry(recipe.input)
    bounds = np.array(imported_geometry.mesh.bounds, dtype=float)
    mins = np.array([bounds[0], bounds[2], bounds[4]], dtype=np.float32)
    maxs = np.array([bounds[1], bounds[3], bounds[5]], dtype=np.float32)
    extents = np.maximum(maxs - mins, 1e-6)

    family = recipe.family.lower()
    structure = recipe.structure or DEFAULT_STRUCTURE_BY_FAMILY.get(family, "Gyroid")
    if family == "solid":
        return _solid_region_model(recipe, imported_geometry, mins, maxs)
    mode = POROUS_MODE_BY_STRUCTURE.get(structure, "Normal") if family == "porous" else "Normal"
    mesh = max(12, min(int(recipe.mesh), 36 if preview else int(recipe.mesh)))
    point_budget = min(int(recipe.point_budget), 500_000) if preview else int(recipe.point_budget)
    values: dict[str, Any] = {
        "length": float(extents[0]),
        "width": float(extents[1]),
        "height": float(extents[2]),
        "mesh": mesh,
        "cell": float(recipe.cell),
        "density": float(recipe.density),
        "tpms": structure,
        "boundary": imported_geometry.name,
        "radius": 1.0,
        "lattice_family": family if family in {"tpms", "lattice", "auxetic"} else "tpms",
        "imported_geometry": imported_geometry,
        "boundary_padding": 0.0,
        "sandwich_enabled": False,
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

    model = generate_model(mode, values, mesh_pts_override=mesh, point_budget=point_budget)
    model.vertices = np.asarray(model.vertices, dtype=np.float32) + mins
    model.title = recipe.name
    model.description = f"{recipe.family}:{structure} | cell {recipe.cell:g} | density {recipe.density:g}%"
    return model


def _solid_region_model(
    recipe: RegionRecipe,
    imported_geometry: ImportedGeometry,
    mins: np.ndarray,
    maxs: np.ndarray,
) -> GeneratedModel:
    mesh = imported_geometry.mesh.extract_surface(algorithm="dataset_surface").triangulate().clean()
    vertices = np.asarray(mesh.points, dtype=np.float32)
    faces = np.asarray(mesh.faces, dtype=np.int32).reshape(-1, 4)[:, 1:4]
    try:
        surface_area = float(mesh.area)
    except Exception:
        surface_area = 0.0
    try:
        solid_volume = abs(float(mesh.volume))
    except Exception:
        solid_volume = 0.0
    return GeneratedModel(
        vertices=vertices,
        faces=faces,
        stats=MeshStats(
            relative_density=1.0,
            porosity=0.0,
            solid_volume=solid_volume,
            surface_area=surface_area,
        ),
        thickness_field=0.0,
        visualization_field=None,
        visualization_label="Regions",
        title=recipe.name,
        description=f"{recipe.family}:Solid | original mesh",
        profile={"solid": 1.0, "section_cap_solid": 1.0},
        grid_min=tuple(float(v) for v in mins),
        grid_max=tuple(float(v) for v in maxs),
        grid_shape=(1, 1, 1),
    )


def generate_region_project(project: RegionProject, preview: bool = False) -> GeneratedModel:
    if not project.regions:
        raise ValueError("Region project has no regions.")
    if _should_generate_merged_region_project(project):
        return generate_merged_region_project(project, preview=preview)

    vertices_parts: list[np.ndarray] = []
    faces_parts: list[np.ndarray] = []
    first_model: GeneratedModel | None = None
    offset = 0
    face_offset = 0
    face_ranges = []
    descriptions = []
    region_models: dict[str, GeneratedModel] = {}
    for index, recipe in enumerate(project.regions):
        recipe.contact_tolerance = _transition_contact_tolerance(project, index) if index < len(project.transitions) else 0.0
        model = generate_region_model(recipe, preview=preview)
        region_models[recipe.name] = model
        if first_model is None:
            first_model = model
        vertices = np.asarray(model.vertices, dtype=np.float32)
        faces = np.asarray(model.faces, dtype=np.int32)
        vertices_parts.append(vertices)
        faces_parts.append(faces + offset)
        offset += len(vertices)
        face_ranges.append({
            "name": recipe.name,
            "family": recipe.family,
            "structure": recipe.structure,
            "color": recipe.color,
            "transparent": bool(getattr(recipe, "transparent", False)),
            "hidden": bool(getattr(recipe, "hidden", False)),
            "invisibility": _recipe_invisibility(recipe),
            "start": face_offset,
            "end": face_offset + len(faces),
        })
        face_offset += len(faces)
        descriptions.append(f"{recipe.name}={recipe.family}:{recipe.structure}")

    bridge_ranges = _append_contact_bridge_meshes(
        project,
        region_models,
        vertices_parts,
        faces_parts,
        offset,
        face_offset,
    )
    face_ranges.extend(bridge_ranges)

    vertices_all = np.vstack(vertices_parts).astype(np.float32, copy=False)
    faces_all = np.vstack(faces_parts).astype(np.int32, copy=False)
    assert first_model is not None
    bounds_min = np.min(vertices_all, axis=0)
    bounds_max = np.max(vertices_all, axis=0)
    return GeneratedModel(
        vertices=vertices_all,
        faces=faces_all,
        stats=first_model.stats if isinstance(first_model.stats, MeshStats) else first_model.stats,
        thickness_field=0.0,
        visualization_field=None,
        visualization_label="Regions",
        title="Region Designer",
        description=" | ".join(descriptions),
        profile={
            "regions": float(len(project.regions)),
            "section_cap_solid": 1.0 if all(region.family.lower() == "solid" for region in project.regions) else 0.0,
        },
        grid_min=tuple(float(v) for v in bounds_min),
        grid_max=tuple(float(v) for v in bounds_max),
        grid_shape=(1, 1, 1),
        overlay_info={
            "mode": "regions",
            "regions": face_ranges,
        },
    )


def _append_contact_bridge_meshes(
    project: RegionProject,
    region_models: dict[str, GeneratedModel],
    vertices_parts: list[np.ndarray],
    faces_parts: list[np.ndarray],
    vertex_offset: int,
    face_offset: int,
) -> list[dict[str, Any]]:
    """Add non-destructive local bridge meshes for CAD contact transitions.

    This keeps CAD contacts academic/safe: transitions add bounded local
    continuity geometry between explicitly connected pairs and never subtract
    or clip imported region meshes.
    """
    bridge_ranges: list[dict[str, Any]] = []
    offset = int(vertex_offset)
    face_cursor = int(face_offset)
    for index, transition in enumerate(project.transitions, start=1):
        left_model = region_models.get(transition.left)
        right_model = region_models.get(transition.right)
        if left_model is None or right_model is None:
            continue
        mesh_data = _contact_bridge_mesh(left_model, right_model, transition)
        if mesh_data is None:
            continue
        vertices, faces = mesh_data
        if len(vertices) == 0 or len(faces) == 0:
            continue
        vertices_parts.append(vertices.astype(np.float32, copy=False))
        faces_parts.append(faces.astype(np.int32, copy=False) + offset)
        offset += int(len(vertices))
        bridge_ranges.append({
            "name": f"M{index}: {transition.left}-{transition.right}",
            "family": "merge",
            "structure": _normalize_merge_method_name(transition.method),
            "color": "#F59E0B",
            "transparent": False,
            "hidden": False,
            "invisibility": 0,
            "start": face_cursor,
            "end": face_cursor + int(len(faces)),
        })
        face_cursor += int(len(faces))
    return bridge_ranges


def _contact_bridge_mesh(
    left_model: GeneratedModel,
    right_model: GeneratedModel,
    transition: TransitionRecipe,
) -> tuple[np.ndarray, np.ndarray] | None:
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
    pair_bounds = np.vstack((left_vertices, right_vertices))
    pair_span = float(np.linalg.norm(np.max(pair_bounds, axis=0) - np.min(pair_bounds, axis=0)))
    tolerance = max(float(getattr(transition, "contact_tolerance", 0.0) or 0.0), 0.0)
    if tolerance <= 0.0:
        return None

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
    axis = direction / max(distance, 1e-6)

    method = merge_method_by_display_name(_normalize_merge_method_name(transition.method))
    params = method.default_parameters()
    params.update(transition.parameters or {})
    radius, segment_count = _contact_bridge_profile_settings(method.key, params, tolerance, pair_span)
    if radius <= 0.0:
        return None

    start = np.asarray(p_left, dtype=np.float32) - axis * tolerance
    end = np.asarray(p_right, dtype=np.float32) + axis * tolerance
    return _tapered_tube_mesh(start, end, radius, method.key, params, segment_count=segment_count)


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
        return left_sample[best], right_sample[int(indices[best])]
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


def _contact_bridge_profile_settings(
    method_key: str,
    params: dict[str, Any],
    tolerance: float,
    pair_span: float,
) -> tuple[float, int]:
    base = max(float(tolerance) * 0.45, float(pair_span) * 0.003)
    strength = float(params.get("blend_strength", params.get("smoothness", params.get("strength", 1.0))) or 1.0)
    strength = max(0.05, min(2.0, strength))
    radius = base * strength
    if method_key == "iq_smin":
        radius *= 1.0 + min(float(params.get("smoothing_k", 0.12)), 1.0) * 0.45
    elif method_key == "gaussian_local":
        radius *= max(0.25, min(1.8, float(params.get("sigma", 0.18)) * 3.0))
    elif method_key == "threshold_grading":
        scale = 0.5 * (float(params.get("start_scale", 1.0)) + float(params.get("end_scale", 1.0)))
        radius *= max(0.25, min(2.5, scale))
    elif method_key == "intersection":
        radius *= 0.65
    elif method_key == "difference":
        radius *= 0.35
    segments = 12 if method_key in {"periodic", "gaussian_local", "threshold_grading"} else 8
    return float(radius), int(segments)


def _tapered_tube_mesh(
    start: np.ndarray,
    end: np.ndarray,
    radius: float,
    method_key: str,
    params: dict[str, Any],
    *,
    segment_count: int,
    resolution: int = 24,
) -> tuple[np.ndarray, np.ndarray] | None:
    axis = np.asarray(end - start, dtype=np.float32)
    length = float(np.linalg.norm(axis))
    if length <= 1e-6:
        return None
    axis = axis / length
    ref = np.array([0.0, 0.0, 1.0], dtype=np.float32)
    if abs(float(np.dot(axis, ref))) > 0.92:
        ref = np.array([0.0, 1.0, 0.0], dtype=np.float32)
    u = np.cross(axis, ref)
    u = u / max(float(np.linalg.norm(u)), 1e-6)
    v = np.cross(axis, u)
    v = v / max(float(np.linalg.norm(v)), 1e-6)

    rings = int(max(4, segment_count)) + 1
    vertices: list[np.ndarray] = []
    for ring_index in range(rings):
        t = ring_index / max(rings - 1, 1)
        center = start + (end - start) * t
        local_radius = radius * _bridge_radius_profile(t, method_key, params)
        for point_index in range(resolution):
            angle = 2.0 * np.pi * point_index / resolution
            vertices.append(center + local_radius * (np.cos(angle) * u + np.sin(angle) * v))
    start_center_index = len(vertices)
    vertices.append(start)
    end_center_index = len(vertices)
    vertices.append(end)

    faces: list[tuple[int, int, int]] = []
    for ring_index in range(rings - 1):
        base_a = ring_index * resolution
        base_b = (ring_index + 1) * resolution
        for point_index in range(resolution):
            a0 = base_a + point_index
            a1 = base_a + ((point_index + 1) % resolution)
            b0 = base_b + point_index
            b1 = base_b + ((point_index + 1) % resolution)
            faces.append((a0, b0, a1))
            faces.append((a1, b0, b1))
    last_ring = (rings - 1) * resolution
    for point_index in range(resolution):
        next_index = (point_index + 1) % resolution
        faces.append((start_center_index, next_index, point_index))
        faces.append((end_center_index, last_ring + point_index, last_ring + next_index))

    return np.asarray(vertices, dtype=np.float32), np.asarray(faces, dtype=np.int32)


def _bridge_radius_profile(t: float, method_key: str, params: dict[str, Any]) -> float:
    t = max(0.0, min(1.0, float(t)))
    smooth = t * t * (3.0 - 2.0 * t)
    base = 0.78 + 0.22 * np.sin(np.pi * t)
    if method_key == "periodic":
        frequency = max(0.5, min(12.0, float(params.get("frequency", 3.0))))
        phase = np.radians(float(params.get("phase", 0.0)))
        amplitude = max(0.0, min(1.0, float(params.get("amplitude", 1.0))))
        return float(base * (1.0 + 0.18 * amplitude * np.sin(2.0 * np.pi * frequency * t + phase)))
    if method_key == "gaussian_local":
        sigma = max(0.05, min(1.0, float(params.get("sigma", 0.18))))
        local = np.exp(-0.5 * ((t - 0.5) / sigma) ** 2)
        return float(0.58 + 0.55 * local)
    if method_key == "threshold_grading":
        start_scale = max(0.2, min(3.0, float(params.get("start_scale", 1.0))))
        end_scale = max(0.2, min(3.0, float(params.get("end_scale", 1.0))))
        return float(base * ((1.0 - smooth) * start_scale + smooth * end_scale))
    if method_key in {"smoothstep", "lerp"}:
        power = max(0.5, min(3.0, float(params.get("profile_power", 1.0))))
        return float(0.72 + 0.32 * np.sin(np.pi * (t ** (1.0 / power))))
    return float(base)


def _should_generate_merged_region_project(project: RegionProject) -> bool:
    # CAD imports are real mesh regions, not a synthetic cuboid split along one
    # axis. The old implicit Hybrid path combines all imported surfaces into one
    # boundary; contact faces and open STL seams can then become false internal
    # clipping planes, which looks like material has been cut out. Keep CAD
    # generation region-local until the contact graph has a real boolean/voxel
    # merge implementation.
    return False


def _transition_contact_tolerance(project: RegionProject, index: int) -> float:
    if 0 <= index < len(project.transitions):
        return max(float(getattr(project.transitions[index], "contact_tolerance", project.contact_tolerance)), 0.0)
    return max(float(project.contact_tolerance), 0.0)


def _combined_imported_geometry(project: RegionProject) -> tuple[ImportedGeometry, np.ndarray, np.ndarray]:
    meshes = [load_imported_geometry(recipe.input).mesh for recipe in project.regions]
    combined = pv.MultiBlock(meshes).combine().extract_surface(algorithm="dataset_surface").triangulate().clean()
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
    structure = recipe.structure or DEFAULT_STRUCTURE_BY_FAMILY.get(family, "Gyroid")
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
        geom = load_imported_geometry(recipe.input)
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
        left_bounds = np.array(load_imported_geometry(left.input).mesh.bounds, dtype=float)
        right_bounds = np.array(load_imported_geometry(right.input).mesh.bounds, dtype=float)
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
    method = merge_method_by_display_name(_normalize_merge_method_name(transition.method))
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


def generate_merged_region_project(project: RegionProject, preview: bool = False) -> GeneratedModel:
    imported_geometry, origin, extents = _combined_imported_geometry(project)
    axis = _merge_axis_from_regions(project)
    axis_index = {"X": 0, "Y": 1, "Z": 2}[axis]
    merge_boundaries = _merge_boundaries_from_regions(project, axis, origin, extents)
    mesh = max(12, min(min(region.mesh for region in project.regions), 34 if preview else 96))
    point_budget = 500_000 if preview else max(region.point_budget for region in project.regions)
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

    model = generate_model("Hybrid", values, mesh_pts_override=mesh, point_budget=point_budget)
    model.vertices = np.asarray(model.vertices, dtype=np.float32) + origin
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


def export_region_project(project: RegionProject, output_path: str, preview: bool = False) -> dict[str, Any]:
    model = generate_region_project(project, preview=preview)
    export_binary_stl(output_path, model.vertices, model.faces, solid_name="ALD Region Project")
    return {
        "output": str(Path(output_path).resolve()),
        "regions": len(project.regions),
        "vertices": int(len(model.vertices)),
        "faces": int(len(model.faces)),
        "description": model.description,
    }


def solidworks_transfer_project(
    project: RegionProject,
    *,
    mesh_cap: int = 22,
    point_budget_cap: int = 200_000,
) -> RegionProject:
    """Return a copy tuned for SolidWorks import speed.

    The normal export path keeps the user's requested detail. SolidWorks is much
    slower at converting dense STL meshes into part geometry, so transfer uses a
    bounded mesh density and point budget.
    """
    transfer_project = copy.deepcopy(project)
    for region in transfer_project.regions:
        region.mesh = max(12, min(int(region.mesh), int(mesh_cap)))
        region.point_budget = max(50_000, min(int(region.point_budget), int(point_budget_cap)))
    return transfer_project


def solidworks_transfer_model(model: GeneratedModel, *, target_faces: int = 80_000) -> GeneratedModel:
    """Reduce transfer mesh size before SolidWorks converts STL to part geometry."""
    faces = np.asarray(model.faces, dtype=np.int32)
    if len(faces) <= int(target_faces):
        return model

    vertices = np.asarray(model.vertices, dtype=np.float32)
    pv_faces = np.hstack((np.full((len(faces), 1), 3, dtype=np.int64), faces.astype(np.int64))).ravel()
    mesh = _triangulated_polydata(vertices, pv_faces)
    if mesh.n_cells <= int(target_faces):
        reduced = mesh
    else:
        reduction = min(0.92, max(0.0, 1.0 - (float(target_faces) / max(float(mesh.n_cells), 1.0))))
        try:
            reduced = _triangulated_polydata_from_mesh(mesh.decimate_pro(reduction, preserve_topology=False))
        except Exception:
            try:
                reduced = _triangulated_polydata_from_mesh(mesh.decimate(reduction))
            except Exception:
                return model

    if reduced.n_cells <= 0 or reduced.n_points <= 0:
        return model
    if not _has_only_triangle_faces(reduced):
        return model

    reduced_faces = np.asarray(reduced.faces, dtype=np.int64).reshape(-1, 4)[:, 1:4].astype(np.int32)
    reduced_vertices = np.asarray(reduced.points, dtype=np.float32)
    return replace(
        model,
        vertices=reduced_vertices,
        faces=reduced_faces,
        description=f"{model.description} | SW transfer {len(reduced_faces)} faces",
    )


def _triangulated_polydata(vertices: np.ndarray, faces: np.ndarray) -> pv.PolyData:
    return _triangulated_polydata_from_mesh(pv.PolyData(vertices, faces))


def _triangulated_polydata_from_mesh(mesh: pv.PolyData) -> pv.PolyData:
    surface = mesh.extract_surface(algorithm="dataset_surface").triangulate().clean()
    if not _has_only_triangle_faces(surface):
        surface = surface.extract_surface(algorithm="dataset_surface").triangulate().clean()
    return surface


def _has_only_triangle_faces(mesh: pv.PolyData) -> bool:
    raw_faces = np.asarray(mesh.faces, dtype=np.int64)
    if raw_faces.size == 0 or raw_faces.size % 4 != 0:
        return False
    return bool(np.all(raw_faces.reshape(-1, 4)[:, 0] == 3))
