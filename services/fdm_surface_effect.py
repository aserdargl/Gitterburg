from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from math import ceil, pi

import numpy as np
import pyvista as pv
from manifold3d import CrossSection, Error, FillRule, Manifold, OpType
from vtkmodules.util.numpy_support import vtk_to_numpy
from vtkmodules.vtkCommonDataModel import vtkPlane
from vtkmodules.vtkFiltersCore import vtkPlaneCutter, vtkStripper

from core.analysis import MeshStats
from core.triangle_geometry import zero_area_triangle_mask
from services.fdm_surface_effect_constants import (
    FDM_DEFAULT_LAYER_THICKNESS,
    FDM_DEFAULT_NOZZLE_DIAMETER,
    FDM_MAX_LAYER_COUNT,
    FDM_MAX_REFINED_FACES,
    FDM_MAX_REFINEMENT_PASSES,
    FDM_PROFILE_LAYER_THICKNESS,
    FDM_PROFILE_NOZZLE_DIAMETER,
)
from services.model_entities import GeneratedModel
from services.model_mesh_parts import materialize_model_mesh
from services.task_cancellation import raise_if_task_cancelled


@dataclass(frozen=True)
class FdmSurfaceEffectResult:
    """Deposited FDM geometry and its layer and path counts."""

    model: GeneratedModel
    metrics: dict[str, float | int | bool]


def apply_fdm_surface_effect(
    model: GeneratedModel, profile: dict, is_cancelled: Callable[[], bool] | None = None,
) -> FdmSurfaceEffectResult:
    """Build layers with a continuous perimeter and rounded nozzle-width roads."""
    raise_if_task_cancelled(is_cancelled)
    model = replace(model)
    vertices, faces = materialize_model_mesh(model)
    layer = _positive_profile_value(profile, FDM_PROFILE_LAYER_THICKNESS, FDM_DEFAULT_LAYER_THICKNESS)
    nozzle = _positive_profile_value(profile, FDM_PROFILE_NOZZLE_DIAMETER, FDM_DEFAULT_NOZZLE_DIAMETER)
    if not len(faces):
        raise ValueError("Select a closed solid target for FDM generation.")

    target = _prepare_fdm_target(vertices, faces)
    z_min, z_max = target.bounds.z_min, target.bounds.z_max
    if z_max <= z_min:
        raise ValueError("The FDM target must have a positive Z height.")
    layer_count = max(1, ceil((z_max - z_min) / layer - 1e-6))
    if layer_count > FDM_MAX_LAYER_COUNT:
        raise ValueError("Too many FDM layers. Increase Layer Thickness.")

    plane, stripper = _section_pipeline(target)
    parts = []
    face_count = printed_layers = path_count = 0
    volume = area = 0.0
    for index in range(layer_count):
        raise_if_task_cancelled(is_cancelled)
        bottom = z_min + index * layer
        height = z_max - bottom if index == layer_count - 1 else layer
        rotated = bool(index % 2)
        section = _solid_section(plane, stripper, bottom + height * 0.5, rotated)
        if section.is_empty():
            continue
        deposited, layer_paths = _deposited_layer(section, height, nozzle, is_cancelled)
        mesh = deposited.translate((0.0, 0.0, bottom)).to_mesh64()
        points = np.asarray(mesh.vert_properties)
        triangles = np.asarray(mesh.tri_verts, dtype=np.int32)
        face_count += len(triangles)
        if face_count > FDM_MAX_REFINED_FACES:
            raise ValueError("FDM mesh is too large. Increase Nozzle Diameter or Layer Thickness.")
        if rotated:
            points = points[:, [1, 0, 2]].copy()
            points[:, 1] *= -1.0
        parts.append((points, triangles))
        volume += deposited.volume()
        area += deposited.surface_area()
        path_count += layer_paths
        printed_layers += 1
    if not parts:
        raise ValueError("No solid FDM sections found. Check the target or reduce Layer Thickness.")
    mesh_size = float(profile.get("mesh_size") or 0.0)
    vertices, faces = _assemble_mesh(parts, face_count, mesh_size, is_cancelled)
    raise_if_task_cancelled(is_cancelled)
    metrics = {
        "enabled": True, "layer_thickness": layer, "nozzle_diameter": nozzle,
        "layer_count": printed_layers, "path_count": path_count, "z_min": z_min,
    }
    return FdmSurfaceEffectResult(_result_model(model, vertices, faces, volume, area, profile, metrics), metrics)


def _prepare_fdm_target(vertices: np.ndarray, faces: np.ndarray) -> pv.PolyData:
    target = pv.PolyData.from_regular_faces(np.asarray(vertices, dtype=np.float64), faces).clean(
        lines_to_points=False, polys_to_lines=False,
    )
    if target.n_cells and not target.n_open_edges:
        return target

    if target.n_cells:
        import trimesh

        mesh = trimesh.Trimesh(vertices=target.points, faces=target.regular_faces, process=False)
        original_face_count = len(mesh.faces)
        # Fill only three- and four-edge boundary loops. Larger openings require a designed repair.
        if trimesh.repair.fill_holes(mesh, use_fan=False):
            added_faces = mesh.faces[original_face_count:]
            if mesh.unique_faces().all() and not zero_area_triangle_mask(mesh.vertices, added_faces).any():
                return pv.PolyData.from_regular_faces(mesh.vertices, mesh.faces)

    raise ValueError("FDM requires a closed solid. Check the target mesh for open or non-manifold edges.")


def _positive_profile_value(profile: dict, key: str, default: float) -> float:
    value = float(profile.get(key, default) or default)
    if not np.isfinite(value) or value <= 0.0:
        raise ValueError(f"{key.replace('_', ' ').capitalize()} must be positive.")
    return value


def _section_pipeline(target: pv.PolyData) -> tuple[vtkPlane, vtkStripper]:
    plane = vtkPlane()
    plane.SetNormal(0, 0, 1)
    cutter = vtkPlaneCutter()
    cutter.SetPlane(plane)
    cutter.SetInputData(target)
    stripper = vtkStripper()
    stripper.SetInputConnection(cutter.GetOutputPort())
    stripper.JoinContiguousSegmentsOn()
    stripper.SetMaximumLength(stripper.GetMaximumLengthMaxValue())
    return plane, stripper


def _solid_section(plane: vtkPlane, stripper: vtkStripper, z: float, rotated: bool) -> CrossSection:
    plane.SetOrigin(0, 0, z)
    stripper.Update()
    section = stripper.GetOutput()
    lines = section.GetLines()
    offsets = vtk_to_numpy(lines.GetOffsetsArray())
    indices = vtk_to_numpy(lines.GetConnectivityArray())
    if not len(indices):
        return CrossSection()
    points = vtk_to_numpy(section.GetPoints().GetData())[:, :2]
    if rotated:
        points = points[:, [1, 0]].copy()
        points[:, 0] *= -1.0
    loops = []
    for start, end in zip(offsets[:-1], offsets[1:]):
        line = indices[start:end]
        if line[0] != line[-1]:
            raise ValueError("FDM found an open section. Repair the target mesh before generating.")
        if len(line) > 3:
            loops.append(points[line[:-1]])
    return CrossSection(loops, FillRule.EvenOdd)


def _section_beads(
    section: CrossSection, height: float, nozzle: float, is_cancelled: Callable[[], bool] | None,
) -> Iterator[Manifold]:
    if section.is_empty():
        return
    x_min, y_min, x_max, y_max = section.bounds()
    width = x_max - x_min
    row_count = max(1, ceil((y_max - y_min) / nozzle - 1e-9))
    y_origin = (y_min + y_max - row_count * nozzle) * 0.5
    if row_count > FDM_MAX_REFINED_FACES // 12:
        raise ValueError("Too many FDM paths in a layer. Increase Nozzle Diameter.")
    bead_outline = _rounded_bead_outline(nozzle, height)
    bead_shape = bead_outline.extrude(width).transform(
        ((0, 0, 1, x_min), (1, 0, 0, y_origin), (0, 1, 0, 0)),
    )
    for row in range(row_count):
        raise_if_task_cancelled(is_cancelled)
        y = row * nozzle
        strip = CrossSection.square((width, nozzle)).translate((x_min, y_origin + y))
        footprint = section ^ strip
        if footprint.is_empty():
            continue
        bead = footprint.extrude(height) ^ bead_shape.translate((0, y, 0))
        if bead.status() != Error.NoError:
            raise ValueError(f"Could not build FDM extrusion geometry ({bead.status().name}).")
        if not bead.is_empty():
            yield from bead.decompose()


def _rounded_bead_outline(nozzle: float, height: float) -> CrossSection:
    """Sample tangent quarter ellipses around a flattened extrusion cross section."""
    radius = np.array([nozzle * 0.15, height * 0.35])
    centers = (
        (nozzle - radius[0], radius[1]),
        (nozzle - radius[0], height - radius[1]),
        (radius[0], height - radius[1]),
        (radius[0], radius[1]),
    )
    outline = []
    for index, center in enumerate(centers):
        angles = np.linspace((index - 1) * pi / 2, index * pi / 2, 9)
        outline.append(center + np.column_stack((np.cos(angles), np.sin(angles))) * radius)
    return CrossSection([np.concatenate(outline)])


def _deposited_layer(
    section: CrossSection, height: float, nozzle: float, is_cancelled: Callable[[], bool] | None,
) -> tuple[Manifold, int]:
    # End the infill at a continuous contour, including around internal holes.
    # The contour keeps its full section through the layer, so no road can cut
    # a notch into the exposed vertical wall.
    interior = section.offset(-nozzle * 0.5)
    perimeter = (section - interior).extrude(height)
    roads = [perimeter]
    face_count = perimeter.num_tri()
    for bead in _section_beads(interior, height, nozzle, is_cancelled):
        face_count += bead.num_tri()
        if face_count > FDM_MAX_REFINED_FACES:
            raise ValueError("FDM mesh is too large. Increase Nozzle Diameter or Layer Thickness.")
        roads.append(bead)
    raise_if_task_cancelled(is_cancelled)
    deposited = Manifold.batch_boolean(roads, OpType.Add)
    if deposited.status() != Error.NoError or deposited.is_empty():
        raise ValueError("Could not join the FDM perimeter and extrusion paths.")
    return deposited, section.num_contour() + len(roads) - 1


def _assemble_mesh(
    parts: list[tuple[np.ndarray, np.ndarray]], face_count: int, mesh_size: float,
    is_cancelled: Callable[[], bool] | None,
) -> tuple[np.ndarray, np.ndarray]:
    vertices, faces = [], []
    offset = 0
    refine = np.isfinite(mesh_size) and mesh_size > 0
    for points, triangles in parts:
        raise_if_task_cancelled(is_cancelled)
        if refine:
            # Refine each layer separately so VTK cannot weld adjoining layers.
            budget = FDM_MAX_REFINED_FACES * len(triangles) // face_count
            points, triangles = _refine_surface(points, triangles, mesh_size, budget)
        vertices.append(points)
        faces.append(triangles + offset)
        offset += len(points)
    return np.concatenate(vertices), np.concatenate(faces)


def _refine_surface(
    vertices: np.ndarray, faces: np.ndarray, mesh_size: float, face_budget: int,
) -> tuple[np.ndarray, np.ndarray]:
    mesh = pv.PolyData.from_regular_faces(vertices, faces)
    for _ in range(FDM_MAX_REFINEMENT_PASSES):
        # A complete pass preserves shared edges. VTK can truncate a capped pass.
        if mesh.n_cells * 4 > face_budget:
            break
        refined = mesh.subdivide_adaptive(max_edge_len=mesh_size, max_n_passes=1)
        if refined.n_cells == mesh.n_cells:
            break
        mesh = refined
    return np.asarray(mesh.points), np.asarray(mesh.regular_faces, dtype=np.int32)


def _result_model(model, vertices, faces, volume, area, profile, metrics) -> GeneratedModel:
    payload = {**model.profile, "fdm_printing": dict(profile), "fdm_layer_metrics": dict(metrics)}
    reference_volume = float(np.prod(np.asarray(model.grid_max) - model.grid_min))
    density = volume / reference_volume if reference_volume > 0.0 else 0.0
    return replace(
        model, vertices=vertices, faces=faces, stats=MeshStats(density, 1.0 - density, volume, area),
        profile=payload, title=f"{model.title} - FDM", description="Layered FDM extrusion geometry.",
        display_mesh=None, beam_preview_geometry=None,
        wall_layer_parts=None, step_native_source=None, mesh_chunks=(),
        solid_signed_field=None, solid_point_transform=None, solid_field_store=None,
        raw_field_store=None, threshold_field_store=None, tpms_support_section=None,
        visualization_field=None, field_view_field=None,
    )
