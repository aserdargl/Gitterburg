from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import vtk
from vtkmodules.util.numpy_support import vtk_to_numpy

from core.analysis import MeshStats
from services.gcode_fdm_importer import GCodeExtrusionSegment, parse_gcode_extrusions
from services.gcode_layer_solidifier_constants import (
    GCODE_SOLIDIFY_DEFAULT_LAYER_THICKNESS,
    GCODE_SOLIDIFY_DEFAULT_MESH_SIZE,
    GCODE_SOLIDIFY_MAX_LOOP_SAMPLE_POINTS,
    GCODE_SOLIDIFY_MIN_LOOP_POINTS,
    GCODE_SOLIDIFY_TOLERANCE,
)
from services.model_entities import GeneratedModel


@dataclass(frozen=True)
class GCodeLayerSolidResult:
    """Solid layer mesh generated from closed G-code contours."""

    model: GeneratedModel
    metrics: dict[str, float | int | bool]


def solidify_gcode_layers(path: str | Path, layer_thickness: float, mesh_size: float | None = None) -> GCodeLayerSolidResult:
    """Build the exterior solid from closed extrusion contours at each Z layer."""
    content = Path(path).read_text(encoding="utf-8", errors="ignore")
    spacing = _mesh_size(mesh_size)
    segments = parse_gcode_extrusions(content, mesh_size=spacing)
    layer = max(float(layer_thickness or GCODE_SOLIDIFY_DEFAULT_LAYER_THICKNESS), GCODE_SOLIDIFY_TOLERANCE)
    vertices, faces, metrics = solidify_segments(segments, layer, spacing)
    return GCodeLayerSolidResult(_model(path, vertices, faces, metrics), metrics)


def solidify_segments(
    segments: list[GCodeExtrusionSegment],
    layer_thickness: float,
    mesh_size: float | None = None,
) -> tuple[np.ndarray, np.ndarray, dict[str, float | int | bool]]:
    """Create solid slab geometry from closed extrusion loops."""
    layer_meshes = []
    loop_count = 0
    spacing = _mesh_size(mesh_size)
    for _z_value, bottom_z, top_z, layer_segments in _layer_spans(segments, layer_thickness):
        loops = _closed_loops(layer_segments)
        if not loops or top_z <= bottom_z:
            continue
        layer_vertices, layer_faces = _solid_layer_mesh(loops, bottom_z, top_z, spacing)
        if layer_vertices.size == 0:
            continue
        layer_meshes.append((layer_vertices, layer_faces))
        loop_count += len(loops)
    vertices, faces = _merge_layer_meshes(layer_meshes)
    metrics = _metrics(vertices, faces, loop_count, len(layer_meshes), layer_thickness)
    return vertices, faces, metrics


def _segments_by_layer(segments: list[GCodeExtrusionSegment]) -> dict[float, list[GCodeExtrusionSegment]]:
    grouped: dict[float, list[GCodeExtrusionSegment]] = {}
    for segment in segments:
        key = round(float(segment.end[2]), 6)
        grouped.setdefault(key, []).append(segment)
    return grouped


def _layer_spans(segments: list[GCodeExtrusionSegment], layer_thickness: float) -> list[tuple[float, float, float, list[GCodeExtrusionSegment]]]:
    spans = []
    previous_top = None
    for z_value, layer_segments in sorted(_segments_by_layer(segments).items()):
        bottom_z = _layer_bottom(z_value, layer_thickness, previous_top)
        spans.append((z_value, bottom_z, z_value, layer_segments))
        previous_top = z_value
    return spans


def _layer_bottom(z_value: float, layer_thickness: float, previous_top: float | None) -> float:
    if previous_top is not None:
        return previous_top
    return max(0.0, float(z_value) - float(layer_thickness))


def _closed_loops(segments: list[GCodeExtrusionSegment]) -> list[np.ndarray]:
    loops = []
    current: list[np.ndarray] = []
    for segment in segments:
        start = np.asarray(segment.start[:2], dtype=np.float32)
        end = np.asarray(segment.end[:2], dtype=np.float32)
        if not current or not _same_point(current[-1], start):
            _append_current_loop(loops, current)
            current = [start]
        current.append(end)
        if len(current) > GCODE_SOLIDIFY_MIN_LOOP_POINTS and _same_point(current[0], current[-1]):
            _append_current_loop(loops, current)
            current = []
    _append_current_loop(loops, current)
    return loops


def _append_current_loop(loops: list[np.ndarray], points: list[np.ndarray]) -> None:
    if len(points) < GCODE_SOLIDIFY_MIN_LOOP_POINTS + 1:
        return
    if not _same_point(points[0], points[-1]):
        return
    loop = np.asarray(points[:-1], dtype=np.float32)
    if abs(_signed_area(loop)) <= GCODE_SOLIDIFY_TOLERANCE:
        return
    loops.append(loop)


def _same_point(first: np.ndarray, second: np.ndarray) -> bool:
    return bool(np.linalg.norm(first - second) <= GCODE_SOLIDIFY_TOLERANCE)


def _signed_area(loop: np.ndarray) -> float:
    x_values = loop[:, 0]
    y_values = loop[:, 1]
    return float(0.5 * np.sum(x_values * np.roll(y_values, -1) - y_values * np.roll(x_values, -1)))


def _solid_layer_mesh(loops: list[np.ndarray], bottom_z: float, top_z: float, mesh_size: float) -> tuple[np.ndarray, np.ndarray]:
    loops = _resampled_loops(_normalized_loops(loops), mesh_size)
    points, triangle_faces = _triangulate_loops(loops, top_z)
    if points.size == 0 or triangle_faces.size == 0:
        return np.empty((0, 3), dtype=np.float32), np.empty((0, 3), dtype=np.int32)
    bottom = points.copy()
    top = points.copy()
    bottom[:, 2] = bottom_z
    top[:, 2] = top_z
    vertices = np.vstack([bottom, top]).astype(np.float32)
    faces = _layer_faces(triangle_faces, loops, len(points))
    return vertices, faces


def _resampled_loops(loops: list[np.ndarray], mesh_size: float) -> list[np.ndarray]:
    return [_resampled_loop(loop, mesh_size) for loop in loops]


def _resampled_loop(loop: np.ndarray, max_edge: float) -> np.ndarray:
    max_edge = _bounded_loop_mesh_size(loop, max_edge)
    points = []
    for index, start in enumerate(loop):
        end = loop[(index + 1) % len(loop)]
        distance = float(np.linalg.norm(end - start))
        steps = max(1, int(np.ceil(distance / max_edge)))
        for step in range(steps):
            factor = step / steps
            points.append((start + (end - start) * factor).tolist())
    return np.asarray(points, dtype=np.float32)


def _bounded_loop_mesh_size(loop: np.ndarray, requested: float) -> float:
    perimeter = _loop_perimeter(loop)
    minimum = perimeter / float(GCODE_SOLIDIFY_MAX_LOOP_SAMPLE_POINTS)
    return max(float(requested), minimum, GCODE_SOLIDIFY_TOLERANCE)


def _loop_perimeter(loop: np.ndarray) -> float:
    shifted = np.roll(loop, -1, axis=0)
    return float(np.sum(np.linalg.norm(shifted - loop, axis=1)))


def _triangulate_loops(loops: list[np.ndarray], z_center: float) -> tuple[np.ndarray, np.ndarray]:
    vtk_points = vtk.vtkPoints()
    vtk_lines = vtk.vtkCellArray()
    point_index = 0
    for loop in loops:
        polyline = vtk.vtkPolyLine()
        polyline.GetPointIds().SetNumberOfIds(len(loop) + 1)
        for index, point in enumerate(loop):
            vtk_points.InsertNextPoint(float(point[0]), float(point[1]), float(z_center))
            polyline.GetPointIds().SetId(index, point_index + index)
        polyline.GetPointIds().SetId(len(loop), point_index)
        point_index += len(loop)
        vtk_lines.InsertNextCell(polyline)
    poly_data = vtk.vtkPolyData()
    poly_data.SetPoints(vtk_points)
    poly_data.SetLines(vtk_lines)
    triangulator = vtk.vtkContourTriangulator()
    triangulator.SetInputData(poly_data)
    triangulator.Update()
    output = triangulator.GetOutput()
    if output.GetNumberOfPoints() == 0 or output.GetNumberOfPolys() == 0:
        return np.empty((0, 3), dtype=np.float32), np.empty((0, 3), dtype=np.int32)
    points = vtk_to_numpy(output.GetPoints().GetData()).astype(np.float32, copy=False)
    faces = _triangulated_faces(output)
    return points, faces


def _normalized_loops(loops: list[np.ndarray]) -> list[np.ndarray]:
    normalized = []
    for index, loop in enumerate(loops):
        hole = _is_hole(loop, loops, index)
        area = _signed_area(loop)
        if hole and area > 0.0:
            loop = loop[::-1]
        elif not hole and area < 0.0:
            loop = loop[::-1]
        normalized.append(loop)
    return normalized


def _is_hole(loop: np.ndarray, loops: list[np.ndarray], index: int) -> bool:
    point = np.mean(loop, axis=0)
    containers = 0
    for other_index, other in enumerate(loops):
        if other_index == index:
            continue
        if abs(_signed_area(other)) <= abs(_signed_area(loop)):
            continue
        if _point_in_polygon(point, other):
            containers += 1
    return bool(containers % 2)


def _point_in_polygon(point: np.ndarray, polygon: np.ndarray) -> bool:
    x_value = float(point[0])
    y_value = float(point[1])
    inside = False
    previous = polygon[-1]
    for current in polygon:
        intersects = ((current[1] > y_value) != (previous[1] > y_value)) and (
            x_value < (previous[0] - current[0]) * (y_value - current[1]) / ((previous[1] - current[1]) or GCODE_SOLIDIFY_TOLERANCE) + current[0]
        )
        if intersects:
            inside = not inside
        previous = current
    return inside


def _triangulated_faces(poly_data) -> np.ndarray:
    offsets = vtk_to_numpy(poly_data.GetPolys().GetOffsetsArray())
    connectivity = vtk_to_numpy(poly_data.GetPolys().GetConnectivityArray())
    faces = []
    for index in range(len(offsets) - 1):
        face = connectivity[offsets[index] : offsets[index + 1]]
        if len(face) == 3:
            faces.append(face.tolist())
    return np.asarray(faces, dtype=np.int32)


def _layer_faces(triangle_faces: np.ndarray, loops: list[np.ndarray], point_count: int) -> np.ndarray:
    faces = []
    faces.extend(triangle_faces[:, ::-1].tolist())
    faces.extend((triangle_faces + point_count).tolist())
    offset = 0
    for loop in loops:
        count = len(loop)
        for index in range(count):
            next_index = (index + 1) % count
            a = offset + index
            b = offset + next_index
            faces.append([a, b, b + point_count])
            faces.append([a, b + point_count, a + point_count])
        offset += count
    return np.asarray(faces, dtype=np.int32)


def _merge_layer_meshes(layer_meshes: list[tuple[np.ndarray, np.ndarray]]) -> tuple[np.ndarray, np.ndarray]:
    if not layer_meshes:
        return np.empty((0, 3), dtype=np.float32), np.empty((0, 3), dtype=np.int32)
    if len(layer_meshes) == 1:
        return layer_meshes[0]

    from manifold3d import Error, Manifold, Mesh, OpType

    # A union removes coincident caps and splits partially overlapping interfaces.
    layers = [
        Manifold(Mesh(vertices, faces.astype(np.uint32)))
        for vertices, faces in layer_meshes
    ]
    solid = Manifold.batch_boolean(layers, OpType.Add)
    if solid.status() != Error.NoError:
        raise ValueError(f"G-code layers could not be joined into a solid ({solid.status().name}).")
    mesh = solid.to_mesh()
    return np.asarray(mesh.vert_properties), np.asarray(mesh.tri_verts, dtype=np.int32)


def _metrics(
    vertices: np.ndarray,
    faces: np.ndarray,
    loop_count: int,
    layer_count: int,
    layer_thickness: float,
) -> dict[str, float | int | bool]:
    return {
        "enabled": bool(vertices.size),
        "layer_thickness": float(layer_thickness),
        "loop_count": loop_count,
        "layer_count": int(layer_count),
        "vertex_count": int(len(vertices)),
        "face_count": int(len(faces)),
        "surface_area": _surface_area(vertices, faces),
    }


def _surface_area(vertices: np.ndarray, faces: np.ndarray) -> float:
    if vertices.size == 0 or faces.size == 0:
        return 0.0
    edge_a = vertices[faces[:, 1]] - vertices[faces[:, 0]]
    edge_b = vertices[faces[:, 2]] - vertices[faces[:, 0]]
    return float(np.sum(0.5 * np.linalg.norm(np.cross(edge_a, edge_b), axis=1)))


def _model(path: str | Path, vertices: np.ndarray, faces: np.ndarray, metrics: dict) -> GeneratedModel:
    grid_min, grid_max = _bounds(vertices)
    return GeneratedModel(
        vertices=vertices,
        faces=faces,
        stats=MeshStats(0.0, 0.0, 0.0, float(metrics.get("surface_area", 0.0) or 0.0)),
        thickness_field=0.0,
        visualization_field=None,
        visualization_label="",
        title=f"Solid G-Code Layers: {Path(path).name}",
        description="Solid FDM geometry generated from closed G-code contours.",
        profile={"gcode_layer_solid": dict(metrics), "source_file": str(path)},
        grid_min=grid_min,
        grid_max=grid_max,
        grid_shape=(1, 1, 1),
    )


def _bounds(vertices: np.ndarray) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    if vertices.size == 0:
        empty = (0.0, 0.0, 0.0)
        return empty, empty
    return tuple(float(v) for v in np.min(vertices, axis=0)), tuple(float(v) for v in np.max(vertices, axis=0))


def _mesh_size(value: float | None) -> float:
    return max(float(value or GCODE_SOLIDIFY_DEFAULT_MESH_SIZE), GCODE_SOLIDIFY_TOLERANCE)
