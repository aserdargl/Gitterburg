from __future__ import annotations

import json
import copy
import logging
import subprocess
import sys
import tempfile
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

_log = logging.getLogger(__name__)


DEFAULT_STRUCTURE_BY_FAMILY = {
    "solid": "Solid",
    "tpms": "Gyroid",
    "lattice": "BCC",
    "auxetic": "ReEntrant",
    "porous": "Voronoi Cell",
}

SOLIDWORKS_BOUNDARY_PADDING_MM = 0.03
STRUCTURED_INTERPHASE_FAMILIES = {"tpms", "lattice", "porous", "auxetic"}
STRUCTURED_INTERPHASE_MIN_EXTENT_MM = 0.04
STRUCTURED_INTERPHASE_PREVIEW_MESH = 12
STRUCTURED_INTERPHASE_FINAL_MESH = 16
STRUCTURED_INTERPHASE_PREVIEW_BUDGET = 60_000
STRUCTURED_INTERPHASE_FINAL_BUDGET = 120_000
STRUCTURED_INTERPHASE_WORKER_TIMEOUT_SEC = 18
STRUCTURED_INTERPHASE_THIN_ASPECT = 8.0
STRUCTURED_INTERPHASE_HEAVY_POINTS = 160_000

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
    interphase_enabled: bool = False
    interphase_thickness: float = 0.25
    interphase_family: str = "solid"
    interphase_structure: str = "Solid"
    interphase_cell: float = 1.0
    interphase_density: float = 30.0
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
            interphase_enabled=bool(item.get("interphase_enabled", False)),
            interphase_thickness=float(item.get("interphase_thickness", 0.25)),
            interphase_family=str(item.get("interphase_family", "solid")).lower(),
            interphase_structure=str(item.get("interphase_structure", "Solid")),
            interphase_cell=float(item.get("interphase_cell", 1.0)),
            interphase_density=float(item.get("interphase_density", 30.0)),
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
    try:
        components = _split_nonmanifold_face_components(mesh)
    except Exception:
        return [mesh]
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

    first_model: GeneratedModel | None = None
    region_models: dict[str, GeneratedModel] = {}
    for index, recipe in enumerate(project.regions):
        recipe.contact_tolerance = _transition_contact_tolerance(project, index) if index < len(project.transitions) else 0.0
        model = generate_region_model(recipe, preview=preview)
        region_models[recipe.name] = model
        if first_model is None:
            first_model = model

    _apply_contact_penetrations(project, region_models)
    interphase_models = _generate_contact_interphases(project, region_models, preview=preview)

    vertices_parts: list[np.ndarray] = []
    faces_parts: list[np.ndarray] = []
    offset = 0
    face_offset = 0
    face_ranges = []
    descriptions = []
    for recipe in project.regions:
        model = region_models[recipe.name]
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

    for interphase in interphase_models:
        model = interphase["model"]
        vertices = np.asarray(model.vertices, dtype=np.float32)
        faces = np.asarray(model.faces, dtype=np.int32)
        vertices_parts.append(vertices)
        faces_parts.append(faces + offset)
        offset += len(vertices)
        face_ranges.append({
            "name": interphase["name"],
            "family": interphase["family"],
            "structure": interphase["structure"],
            "color": interphase["color"],
            "transparent": False,
            "hidden": False,
            "invisibility": 0,
            "start": face_offset,
            "end": face_offset + len(faces),
        })
        face_offset += len(faces)
        descriptions.append(f"{interphase['name']}={interphase['family']}:{interphase['structure']}")
    interphase_warnings = [
        {"name": interphase["name"], **interphase["warning"]}
        for interphase in interphase_models
        if isinstance(interphase.get("warning"), dict)
    ]

    vertices_all = np.vstack(vertices_parts).astype(np.float32, copy=False)
    faces_all = np.vstack(faces_parts).astype(np.int32, copy=False)
    overlap_values = _region_overlap_vertex_field(project, region_models, vertices_parts[:len(project.regions)])
    visualization_label = "Overlap Density"
    if len(project.regions) > 1 and overlap_values.size and float(np.ptp(overlap_values)) <= 1e-9:
        overlap_values = np.concatenate(
            [
                np.full(len(vertices), float(index + 1), dtype=np.float32)
                for index, vertices in enumerate(vertices_parts[:len(project.regions)])
            ]
        ).astype(np.float32, copy=False)
        visualization_label = "Region Index"
    if len(vertices_parts) > len(project.regions):
        interphase_values = [
            np.full(len(vertices), float(len(project.regions) + index + 1), dtype=np.float32)
            if visualization_label == "Region Index"
            else np.full(len(vertices), 1.0, dtype=np.float32)
            for index, vertices in enumerate(vertices_parts[len(project.regions):])
        ]
        if interphase_values:
            overlap_values = np.concatenate([overlap_values, *interphase_values]).astype(np.float32, copy=False)
    assert first_model is not None
    bounds_min = np.min(vertices_all, axis=0)
    bounds_max = np.max(vertices_all, axis=0)
    return GeneratedModel(
        vertices=vertices_all,
        faces=faces_all,
        stats=first_model.stats if isinstance(first_model.stats, MeshStats) else first_model.stats,
        thickness_field=0.0,
        visualization_field=overlap_values,
        visualization_label=visualization_label,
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
            "warnings": interphase_warnings,
        },
    )


def replace_region_in_project_model(
    current_model: GeneratedModel,
    project: RegionProject,
    region_index: int,
    region_model: GeneratedModel,
) -> GeneratedModel:
    overlay = getattr(current_model, "overlay_info", None)
    if not isinstance(overlay, dict) or overlay.get("mode") != "regions":
        raise ValueError("Current model does not contain replaceable region ranges.")
    ranges = list(overlay.get("regions", []))
    if region_index < 0 or region_index >= len(project.regions) or region_index >= len(ranges):
        raise IndexError("Region index is out of range.")

    current_vertices = np.asarray(current_model.vertices, dtype=np.float32)
    current_faces = np.asarray(current_model.faces, dtype=np.int32)
    current_values = getattr(current_model, "visualization_field", None)
    has_vertex_values = isinstance(current_values, np.ndarray) and current_values.ndim == 1 and len(current_values) == len(current_vertices)

    vertices_parts: list[np.ndarray] = []
    faces_parts: list[np.ndarray] = []
    value_parts: list[np.ndarray] = []
    face_ranges: list[dict[str, Any]] = []
    vertex_offset = 0
    face_offset = 0

    for index, recipe in enumerate(project.regions):
        if index == region_index:
            vertices = np.asarray(region_model.vertices, dtype=np.float32)
            faces = np.asarray(region_model.faces, dtype=np.int32)
            values = np.zeros(len(vertices), dtype=np.float32)
        else:
            region_range = ranges[index]
            start = max(0, min(int(region_range.get("start", 0)), len(current_faces)))
            end = max(start, min(int(region_range.get("end", start)), len(current_faces)))
            faces_slice = current_faces[start:end]
            if faces_slice.size:
                used = np.unique(faces_slice.reshape(-1))
                vertices = current_vertices[used]
                remap = np.full(len(current_vertices), -1, dtype=np.int32)
                remap[used] = np.arange(len(used), dtype=np.int32)
                faces = remap[faces_slice]
                values = np.asarray(current_values[used], dtype=np.float32) if has_vertex_values else np.zeros(len(vertices), dtype=np.float32)
            else:
                vertices = np.empty((0, 3), dtype=np.float32)
                faces = np.empty((0, 3), dtype=np.int32)
                values = np.empty((0,), dtype=np.float32)

        if len(vertices):
            vertices_parts.append(vertices)
            faces_parts.append(faces + vertex_offset)
            value_parts.append(values)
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
        vertex_offset += len(vertices)
        face_offset += len(faces)

    vertices_all = np.vstack(vertices_parts).astype(np.float32, copy=False) if vertices_parts else np.empty((0, 3), dtype=np.float32)
    faces_all = np.vstack(faces_parts).astype(np.int32, copy=False) if faces_parts else np.empty((0, 3), dtype=np.int32)
    values_all = np.concatenate(value_parts).astype(np.float32, copy=False) if value_parts else np.empty((0,), dtype=np.float32)
    if len(vertices_all):
        bounds_min = np.min(vertices_all, axis=0)
        bounds_max = np.max(vertices_all, axis=0)
    else:
        bounds_min = np.zeros(3, dtype=np.float32)
        bounds_max = np.ones(3, dtype=np.float32)

    return GeneratedModel(
        vertices=vertices_all,
        faces=faces_all,
        stats=current_model.stats,
        thickness_field=getattr(current_model, "thickness_field", 0.0),
        visualization_field=values_all,
        visualization_label=getattr(current_model, "visualization_label", "Overlap Density"),
        title=getattr(current_model, "title", "Region Designer"),
        description=getattr(current_model, "description", ""),
        profile=getattr(current_model, "profile", {}),
        grid_min=tuple(float(v) for v in bounds_min),
        grid_max=tuple(float(v) for v in bounds_max),
        grid_shape=(1, 1, 1),
        overlay_info={
            "mode": "regions",
            "regions": face_ranges,
        },
    )


def _apply_contact_penetrations(project: RegionProject, region_models: dict[str, GeneratedModel]) -> None:
    """Extend selected contact-side surfaces into their paired region.

    Contacts must not create a separate M body. The merge tolerance is interpreted
    as local penetration depth on the selected region: Auto Small, left, right,
    or both.
    """
    for transition in project.transitions:
        tolerance = max(float(getattr(transition, "contact_tolerance", 0.0) or 0.0), 0.0)
        if tolerance <= 0.0:
            continue
        left_model = region_models.get(transition.left)
        right_model = region_models.get(transition.right)
        if left_model is None or right_model is None:
            continue
        axis = _contact_axis(left_model, right_model)
        if axis is None:
            continue
        method = merge_method_by_display_name(_normalize_merge_method_name(transition.method))
        params = method.default_parameters()
        params.update(getattr(transition, "parameters", {}) or {})
        selection = _penetrating_region_selection(transition, left_model, right_model)
        if selection in {"left", "both"}:
            _penetrate_model_vertices(left_model, axis, tolerance, method.key, params, positive_side=True)
        if selection in {"right", "both"}:
            _penetrate_model_vertices(right_model, axis, tolerance, method.key, params, positive_side=False)


def _generate_contact_interphases(
    project: RegionProject,
    region_models: dict[str, GeneratedModel],
    *,
    preview: bool = False,
) -> list[dict[str, Any]]:
    regions_by_name = {region.name: region for region in project.regions}
    generated: list[dict[str, Any]] = []
    for index, transition in enumerate(project.transitions):
        if not bool(getattr(transition, "interphase_enabled", False)):
            continue
        thickness = max(float(getattr(transition, "interphase_thickness", 0.0) or 0.0), 0.0)
        if thickness <= 0.0:
            continue
        left_model = region_models.get(transition.left)
        right_model = region_models.get(transition.right)
        left_recipe = regions_by_name.get(transition.left)
        right_recipe = regions_by_name.get(transition.right)
        if left_model is None or right_model is None or left_recipe is None or right_recipe is None:
            continue
        bounds = _contact_interphase_bounds(left_model, right_model, thickness)
        if bounds is None:
            continue
        family = str(getattr(transition, "interphase_family", "solid") or "solid").lower()
        structure = str(getattr(transition, "interphase_structure", "Solid") or DEFAULT_STRUCTURE_BY_FAMILY.get(family, "Solid"))
        if family in STRUCTURED_INTERPHASE_FAMILIES:
            model = _structured_interphase_model(transition, family, structure, left_recipe, right_recipe, bounds, preview=preview)
            if model is None:
                model = _solid_interphase_model(bounds, title=f"M{index + 1} Interphase")
                model.description = f"solid fallback for {family}:{structure} interphase"
                family = "solid"
                structure = "Solid"
        else:
            family = "solid"
            structure = "Solid"
            model = _solid_interphase_model(bounds, title=f"M{index + 1} Interphase")
        if len(np.asarray(model.vertices)) == 0 or len(np.asarray(model.faces)) == 0:
            continue
        generated.append({
            "name": f"M{index + 1} Interphase",
            "family": family,
            "structure": structure,
            "color": "#F6C85F",
            "model": model,
            "warning": _interphase_warning_from_model(model),
        })
    return generated


def _contact_interphase_bounds(
    left_model: GeneratedModel,
    right_model: GeneratedModel,
    thickness: float,
) -> np.ndarray | None:
    left_vertices = np.asarray(left_model.vertices, dtype=np.float32)
    right_vertices = np.asarray(right_model.vertices, dtype=np.float32)
    if left_vertices.size == 0 or right_vertices.size == 0:
        return None
    left_min = np.min(left_vertices, axis=0)
    left_max = np.max(left_vertices, axis=0)
    right_min = np.min(right_vertices, axis=0)
    right_max = np.max(right_vertices, axis=0)
    left_center = (left_min + left_max) * 0.5
    right_center = (right_min + right_max) * 0.5
    direction = right_center - left_center
    axis_index = int(np.argmax(np.abs(direction)))
    if abs(float(direction[axis_index])) < 1e-9:
        axis = _contact_axis(left_model, right_model)
        if axis is None:
            axis_index = int(np.argmax(np.maximum(left_max, right_max) - np.minimum(left_min, right_min)))
        else:
            axis_index = int(np.argmax(np.abs(axis)))

    bounds = np.zeros((3, 2), dtype=np.float32)
    half = max(float(thickness), 1e-6) * 0.5
    if left_center[axis_index] <= right_center[axis_index]:
        contact = (float(left_max[axis_index]) + float(right_min[axis_index])) * 0.5
    else:
        contact = (float(right_max[axis_index]) + float(left_min[axis_index])) * 0.5
    bounds[axis_index, 0] = contact - half
    bounds[axis_index, 1] = contact + half
    for idx in range(3):
        if idx == axis_index:
            continue
        overlap_min = max(float(left_min[idx]), float(right_min[idx]))
        overlap_max = min(float(left_max[idx]), float(right_max[idx]))
        if overlap_max > overlap_min:
            bounds[idx, 0] = overlap_min
            bounds[idx, 1] = overlap_max
        else:
            bounds[idx, 0] = min(float(left_min[idx]), float(right_min[idx]))
            bounds[idx, 1] = max(float(left_max[idx]), float(right_max[idx]))
    if np.any((bounds[:, 1] - bounds[:, 0]) <= 1e-6):
        return None
    return bounds


def _solid_interphase_model(bounds: np.ndarray, title: str) -> GeneratedModel:
    mesh = pv.Box(bounds=(bounds[0, 0], bounds[0, 1], bounds[1, 0], bounds[1, 1], bounds[2, 0], bounds[2, 1])).triangulate()
    vertices = np.asarray(mesh.points, dtype=np.float32)
    faces = np.asarray(mesh.faces, dtype=np.int32).reshape(-1, 4)[:, 1:4]
    return GeneratedModel(
        vertices=vertices,
        faces=faces,
        stats=MeshStats(relative_density=1.0, porosity=0.0, solid_volume=abs(float(mesh.volume)), surface_area=float(mesh.area)),
        thickness_field=0.0,
        visualization_field=None,
        visualization_label="Interphase",
        title=title,
        description="solid interphase",
        profile={"solid": 1.0, "section_cap_solid": 1.0},
        grid_min=tuple(float(v) for v in bounds[:, 0]),
        grid_max=tuple(float(v) for v in bounds[:, 1]),
        grid_shape=(1, 1, 1),
    )


def _structured_interphase_model(
    transition: TransitionRecipe,
    family: str,
    structure: str,
    left_recipe: RegionRecipe,
    right_recipe: RegionRecipe,
    bounds: np.ndarray,
    *,
    preview: bool = False,
) -> GeneratedModel | None:
    extents = np.asarray(bounds[:, 1] - bounds[:, 0], dtype=np.float32)
    if not _structured_interphase_bounds_are_safe(extents):
        return None

    mode, values, mesh, point_budget, lighten_info = _structured_interphase_spec(
        transition,
        family,
        structure,
        left_recipe,
        right_recipe,
        extents,
        preview=preview,
    )
    model = _run_structured_interphase_worker(mode, values, mesh, point_budget)
    if model is None:
        return None
    model.vertices = np.asarray(model.vertices, dtype=np.float32) + bounds[:, 0]
    model.title = "Interphase"
    model.description = f"{family}:{values['tpms']} interphase"
    if lighten_info:
        model.debug_label = json.dumps({"interphase_auto_lighten": lighten_info}, ensure_ascii=False)
    return model


def _structured_interphase_bounds_are_safe(extents: np.ndarray) -> bool:
    if not np.all(np.isfinite(extents)):
        return False
    if np.any(extents < STRUCTURED_INTERPHASE_MIN_EXTENT_MM):
        return False
    return float(np.prod(extents, dtype=np.float64)) > 1e-7


def _structured_interphase_spec(
    transition: TransitionRecipe,
    family: str,
    structure: str,
    left_recipe: RegionRecipe,
    right_recipe: RegionRecipe,
    extents: np.ndarray,
    *,
    preview: bool,
) -> tuple[str, dict[str, Any], int, int, dict[str, Any] | None]:
    max_mesh = STRUCTURED_INTERPHASE_PREVIEW_MESH if preview else STRUCTURED_INTERPHASE_FINAL_MESH
    point_budget = STRUCTURED_INTERPHASE_PREVIEW_BUDGET if preview else STRUCTURED_INTERPHASE_FINAL_BUDGET
    mesh = max(10, min(int(min(left_recipe.mesh, right_recipe.mesh)), max_mesh))
    cell = max(
        float(getattr(transition, "interphase_cell", 1.0) or ((left_recipe.cell + right_recipe.cell) * 0.5)),
        1e-6,
    )
    estimated_points = _structured_interphase_estimated_points(extents, cell, mesh)
    aspect = float(np.max(extents) / max(float(np.min(extents)), 1e-6))
    requested_mesh = mesh
    requested_budget = point_budget
    lighten_info: dict[str, Any] | None = None
    if aspect >= STRUCTURED_INTERPHASE_THIN_ASPECT or estimated_points > STRUCTURED_INTERPHASE_HEAVY_POINTS:
        mesh = max(8, min(mesh, 10 if preview else 12))
        point_budget = min(point_budget, 45_000 if preview else 80_000)
        lighten_info = {
            "reason": "Thin/high-aspect or heavy interphase band",
            "aspect_ratio": round(aspect, 2),
            "estimated_points": int(estimated_points),
            "requested_mesh": int(requested_mesh),
            "applied_mesh": int(mesh),
            "requested_point_budget": int(requested_budget),
            "applied_point_budget": int(point_budget),
            "recommended_cell_mm": _recommended_interphase_cell(extents, cell),
            "recommendation": _interphase_recommendation_text(family, extents, cell, mesh, point_budget),
        }
    mode = POROUS_MODE_BY_STRUCTURE.get(structure, "Normal") if family == "porous" else "Normal"
    values = {
        "length": float(extents[0]),
        "width": float(extents[1]),
        "height": float(extents[2]),
        "mesh": mesh,
        "cell": cell,
        "density": float(getattr(transition, "interphase_density", 30.0) or ((left_recipe.density + right_recipe.density) * 0.5)),
        "tpms": structure,
        "boundary": "Cuboid",
        "radius": 1.0,
        "lattice_family": family if family in {"tpms", "lattice", "auxetic"} else "tpms",
        "sandwich_enabled": False,
    }
    if family == "porous":
        values["_preview"] = True
        values["grid_size"] = min(mesh, 12 if preview else 14)
        values.update({
            "seed_count": 12,
            "random_seed": 42,
            "foam_sigma": 1.6,
            "weight_scale": 0.35,
            "centroidal_iterations": 1,
            "weighted_voronoi": True,
            "centroidal_voronoi": True,
        })
        if lighten_info is None:
            lighten_info = {
                "reason": "Porous interphase uses bounded stochastic settings",
                "aspect_ratio": round(aspect, 2),
                "estimated_points": int(estimated_points),
                "requested_mesh": int(requested_mesh),
                "applied_mesh": int(mesh),
                "requested_point_budget": int(requested_budget),
                "applied_point_budget": int(point_budget),
                "recommended_cell_mm": _recommended_interphase_cell(extents, cell),
                "recommendation": _interphase_recommendation_text(family, extents, cell, mesh, point_budget),
            }
        lighten_info.update({
            "grid_size": int(values["grid_size"]),
            "seed_count": int(values["seed_count"]),
            "centroidal_iterations": int(values["centroidal_iterations"]),
        })
    return mode, values, mesh, point_budget, lighten_info


def _structured_interphase_estimated_points(extents: np.ndarray, cell: float, mesh: int) -> int:
    dims = np.maximum(np.asarray(extents, dtype=np.float64) / max(float(cell), 1e-6), 1e-6)
    counts = np.maximum(np.round(float(mesh) * dims), 8).astype(np.int64)
    return int(np.prod(counts, dtype=np.int64))


def _recommended_interphase_cell(extents: np.ndarray, current_cell: float) -> float:
    thin = max(float(np.min(extents)), STRUCTURED_INTERPHASE_MIN_EXTENT_MM)
    broad = max(float(np.max(extents)), thin)
    target = max(float(current_cell), thin * 1.5, broad / 16.0)
    return round(float(target), 3)


def _interphase_recommendation_text(
    family: str,
    extents: np.ndarray,
    cell: float,
    mesh: int,
    point_budget: int,
) -> str:
    recommended_cell = _recommended_interphase_cell(extents, cell)
    base = f"Use cell >= {recommended_cell:g} mm, mesh {int(mesh)} or lower, point budget <= {int(point_budget)}."
    if family == "porous":
        return f"{base} For porous interphase, validate first with Solid or TPMS; then increase porous detail gradually."
    return base


def _interphase_warning_from_model(model: GeneratedModel) -> dict[str, Any] | None:
    try:
        payload = json.loads(str(getattr(model, "debug_label", "") or "{}"))
    except Exception:
        return None
    warning = payload.get("interphase_auto_lighten")
    return warning if isinstance(warning, dict) else None


def _run_structured_interphase_worker(
    mode: str,
    values: dict[str, Any],
    mesh: int,
    point_budget: int,
) -> GeneratedModel | None:
    payload = {
        "mode": mode,
        "values": values,
        "mesh": mesh,
        "point_budget": point_budget,
    }
    try:
        with tempfile.TemporaryDirectory(prefix="ald_interphase_") as tmp:
            work_dir = Path(tmp)
            input_path = work_dir / "input.json"
            output_path = work_dir / "output.npz"
            input_path.write_text(json.dumps(payload), encoding="utf-8")
            command = (
                [sys.executable, "--interphase-worker", str(input_path), str(output_path)]
                if getattr(sys, "frozen", False)
                else [sys.executable, "-m", "services.region_project_interphase_worker", str(input_path), str(output_path)]
            )
            result = subprocess.run(
                command,
                cwd=str(Path(__file__).resolve().parents[1]),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=STRUCTURED_INTERPHASE_WORKER_TIMEOUT_SEC,
                check=False,
            )
            if result.returncode != 0 or not output_path.exists():
                _log.warning("Structured interphase worker failed: %s %s", result.returncode, result.stderr[-1000:])
                return None
            return load_generated_model_npz(output_path)
    except Exception as exc:
        _log.warning("Structured interphase worker could not run: %s", exc)
        return None


def _field_payload(field: Any) -> tuple[str, np.ndarray]:
    if field is None:
        return "none", np.zeros(1, dtype=np.float32)
    if np.isscalar(field):
        return "scalar", np.asarray([float(field)], dtype=np.float32)
    return "array", np.asarray(field, dtype=np.float32)


def save_generated_model_npz(model: GeneratedModel, path: str | Path) -> None:
    field_kind, field_values = _field_payload(model.visualization_field)
    metadata = {
        "visualization_field": field_kind,
        "visualization_label": model.visualization_label,
        "title": model.title,
        "description": model.description,
        "profile": model.profile,
        "grid_min": model.grid_min,
        "grid_max": model.grid_max,
        "grid_shape": model.grid_shape,
        "debug_label": getattr(model, "debug_label", ""),
        "overlay_info": getattr(model, "overlay_info", None),
        "thickness_field": float(model.thickness_field) if np.isscalar(model.thickness_field) else 0.0,
    }
    np.savez_compressed(
        path,
        vertices=np.asarray(model.vertices, dtype=np.float32),
        faces=np.asarray(model.faces, dtype=np.int32),
        stats=np.asarray(
            [
                model.stats.relative_density,
                model.stats.porosity,
                model.stats.solid_volume,
                model.stats.surface_area,
            ],
            dtype=np.float64,
        ),
        visualization_field=field_values,
        metadata=np.asarray(json.dumps(metadata), dtype=np.str_),
    )


def load_generated_model_npz(path: str | Path) -> GeneratedModel:
    with np.load(path, allow_pickle=False) as data:
        metadata = json.loads(str(data["metadata"].item()))
        stats_values = data["stats"].astype(np.float64, copy=False)
        field_kind = str(metadata.get("visualization_field", "none"))
        if field_kind == "array":
            visualization_field: np.ndarray | float | None = data["visualization_field"].astype(np.float32, copy=False)
        elif field_kind == "scalar":
            visualization_field = float(data["visualization_field"][0])
        else:
            visualization_field = None
        return GeneratedModel(
            vertices=data["vertices"].astype(np.float32, copy=False),
            faces=data["faces"].astype(np.int32, copy=False),
            stats=MeshStats(
                relative_density=float(stats_values[0]),
                porosity=float(stats_values[1]),
                solid_volume=float(stats_values[2]),
                surface_area=float(stats_values[3]),
            ),
            thickness_field=float(metadata.get("thickness_field", 0.0)),
            visualization_field=visualization_field,
            visualization_label=metadata.get("visualization_label"),
            title=metadata.get("title", "Interphase"),
            description=metadata.get("description", ""),
            profile=dict(metadata.get("profile", {})),
            grid_min=tuple(float(v) for v in metadata.get("grid_min", (0.0, 0.0, 0.0))),
            grid_max=tuple(float(v) for v in metadata.get("grid_max", (0.0, 0.0, 0.0))),
            grid_shape=tuple(int(v) for v in metadata.get("grid_shape", (1, 1, 1))),
            debug_label=str(metadata.get("debug_label", "") or ""),
            overlay_info=metadata.get("overlay_info") if isinstance(metadata.get("overlay_info"), dict) else None,
        )


def _region_overlap_vertex_field(
    project: RegionProject,
    region_models: dict[str, GeneratedModel],
    vertices_parts: list[np.ndarray],
) -> np.ndarray:
    values_parts: list[np.ndarray] = []
    regions = list(project.regions)
    for index, recipe in enumerate(regions):
        vertices = np.asarray(vertices_parts[index], dtype=np.float32)
        values = np.ones(len(vertices), dtype=np.float32)
        for other in regions:
            if other.name == recipe.name:
                continue
            other_model = region_models.get(other.name)
            if other_model is None:
                continue
            inside = _points_inside_model(vertices, other_model)
            if inside is not None:
                values += inside.astype(np.float32, copy=False)
        values_parts.append(values)
    if not values_parts:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(values_parts).astype(np.float32, copy=False)


def _points_inside_model(points: np.ndarray, model: GeneratedModel) -> np.ndarray | None:
    points = np.asarray(points, dtype=np.float32)
    vertices = np.asarray(model.vertices, dtype=np.float32)
    faces = np.asarray(model.faces, dtype=np.int32)
    if len(points) == 0 or len(vertices) == 0 or len(faces) == 0:
        return None
    try:
        padded_faces = np.column_stack((np.full(len(faces), 3, dtype=np.int32), faces)).ravel()
        surface = pv.PolyData(vertices, padded_faces).triangulate().clean()
        if surface.n_points <= 0 or surface.n_cells <= 0:
            return None
        probe = pv.PolyData(points)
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
    vertices = np.asarray(model.vertices, dtype=np.float32)
    if vertices.size == 0:
        return 0.0
    spans = np.maximum(np.max(vertices, axis=0) - np.min(vertices, axis=0), 1e-6)
    return float(np.prod(spans))


def _penetrate_model_vertices(
    model: GeneratedModel,
    axis: np.ndarray,
    tolerance: float,
    method_key: str,
    params: dict[str, Any],
    *,
    positive_side: bool,
) -> None:
    vertices = np.asarray(model.vertices, dtype=np.float32)
    if vertices.size == 0:
        return
    axis = np.asarray(axis, dtype=np.float32)
    axis = axis / max(float(np.linalg.norm(axis)), 1e-6)
    projections = vertices @ axis
    span = float(np.max(projections) - np.min(projections))
    if span <= 1e-6:
        return
    band, strength, center_shift, profile_power = _penetration_profile_settings(method_key, params, span, tolerance)
    if positive_side:
        distance_from_contact_side = float(np.max(projections)) - projections - center_shift
        direction = axis
    else:
        distance_from_contact_side = projections - float(np.min(projections)) - center_shift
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
