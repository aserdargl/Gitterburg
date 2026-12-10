from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

import numpy as np

from core.analysis import MeshStats
from services.gcode_fdm_constants import (
    GCODE_ABSOLUTE_EXTRUSION_COMMAND,
    GCODE_ABSOLUTE_POSITION_COMMAND,
    GCODE_ARC_MAX_SEGMENT_ANGLE_RAD,
    GCODE_ARC_MAX_SEGMENTS,
    GCODE_ARC_MIN_SEGMENTS,
    GCODE_CLOCKWISE_ARC_COMMANDS,
    GCODE_COUNTERCLOCKWISE_ARC_COMMANDS,
    GCODE_DEFAULT_LAYER_THICKNESS,
    GCODE_DEFAULT_NOZZLE_DIAMETER,
    GCODE_EXTRUSION_EPSILON,
    GCODE_LAYER_HEIGHT_METADATA_KEYS,
    GCODE_METADATA_ASSIGNMENT_PATTERN,
    GCODE_MIN_POSITIVE_VALUE,
    GCODE_NOZZLE_DIAMETER_METADATA_KEYS,
    GCODE_POSITION_COMMANDS,
    GCODE_RELATIVE_EXTRUSION_COMMAND,
    GCODE_RELATIVE_POSITION_COMMAND,
    GCODE_SET_POSITION_COMMAND,
)
from services.model_entities import GeneratedModel


@dataclass(frozen=True)
class GCodeExtrusionSegment:
    """Extruding G-code motion segment."""

    start: np.ndarray
    end: np.ndarray
    extrusion: float


@dataclass(frozen=True)
class GCodeFdmImportResult:
    """Imported G-code mesh and metrics."""

    model: GeneratedModel
    metrics: dict[str, float | int | bool]


def import_gcode_as_fdm_model(
    path: str | Path, layer_thickness: float, nozzle_diameter: float, *, mesh_size: float | None = None,
) -> GCodeFdmImportResult:
    """Convert extruding G-code moves into a layer-wise FDM mesh."""
    content = Path(path).read_text(encoding="utf-8", errors="ignore")
    segments = parse_gcode_extrusions(content, mesh_size=mesh_size)
    metadata = parse_gcode_printing_metadata(content)
    layer = _metadata_value(metadata, "layer_thickness", layer_thickness, GCODE_DEFAULT_LAYER_THICKNESS)
    nozzle = _metadata_value(metadata, "nozzle_diameter", nozzle_diameter, GCODE_DEFAULT_NOZZLE_DIAMETER)
    vertices, faces = build_gcode_bead_mesh(segments, layer, nozzle)
    metrics = _metrics(vertices, faces, segments, layer, nozzle)
    metrics.update(metadata)
    metrics["metadata_keys"] = sorted(metadata)
    return GCodeFdmImportResult(_model(path, vertices, faces, metrics), metrics)


def parse_gcode_extrusions(content: str, *, mesh_size: float | None = None) -> list[GCodeExtrusionSegment]:
    """Parse G-code and return only positive-extrusion motion segments."""
    reader = GCodeExtrusionReader(mesh_size)
    return [segment for line in content.splitlines() for segment in reader.read(line)]


class GCodeExtrusionReader:
    """Track motion and extrusion modes across successive lines of G-code."""

    def __init__(self, mesh_size: float | None = None):
        self.state = _initial_state()
        self.mesh_size = mesh_size

    def read(self, raw_line: str) -> tuple[GCodeExtrusionSegment, ...] | list[GCodeExtrusionSegment]:
        command, params = _parse_line(raw_line)
        state = self.state
        if command is None:
            return ()
        _update_modes(command, state)
        if command == GCODE_SET_POSITION_COMMAND:
            _apply_set_position(params, state)
        elif command in GCODE_POSITION_COMMANDS:
            segment = _move_segment(params, state)
            if segment is not None:
                return (segment,)
        elif command in GCODE_CLOCKWISE_ARC_COMMANDS | GCODE_COUNTERCLOCKWISE_ARC_COMMANDS:
            return _arc_segments(command, params, state, self.mesh_size)
        return ()


def parse_gcode_printing_metadata(content: str) -> dict[str, float]:
    """Read printable FDM parameter metadata from G-code comments/settings."""
    metadata = {}
    for line in content.splitlines():
        key, value = _metadata_assignment(line)
        if key in GCODE_LAYER_HEIGHT_METADATA_KEYS:
            metadata["layer_thickness"] = value
        elif key in GCODE_NOZZLE_DIAMETER_METADATA_KEYS:
            metadata["nozzle_diameter"] = value
    return metadata


def build_gcode_bead_mesh(
    segments: list[GCodeExtrusionSegment],
    layer_thickness: float,
    nozzle_diameter: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Create continuous nozzle bead mesh for extrusion paths."""
    vertices = []
    faces = []
    for path in _continuous_paths(segments):
        _append_path_bead(vertices, faces, path, layer_thickness, nozzle_diameter)
    if not vertices:
        return np.empty((0, 3), dtype=np.float32), np.empty((0, 3), dtype=np.int32)
    return np.asarray(vertices, dtype=np.float32), np.asarray(faces, dtype=np.int32)


def _metadata_assignment(line: str) -> tuple[str, float | None]:
    match = re.search(GCODE_METADATA_ASSIGNMENT_PATTERN, line)
    if not match:
        return "", None
    return _metadata_key(match.group(1)), float(match.group(2))


def _metadata_key(raw_key: str) -> str:
    key = re.sub(r"\[\d+\]", "", raw_key).strip().lower()
    return re.sub(r"\s+", " ", key)


def _metadata_value(metadata: dict[str, float], key: str, fallback: float, default: float) -> float:
    return _positive(metadata.get(key, fallback), default)


def _initial_state() -> dict[str, object]:
    return {
        "position": np.zeros(3, dtype=np.float32),
        "e": 0.0,
        "absolute_xyz": True,
        "absolute_e": True,
    }


def _parse_line(raw_line: str) -> tuple[str | None, dict[str, float]]:
    line = raw_line.split(";", 1)[0].strip()
    if not line:
        return None, {}
    tokens = line.split()
    command = tokens[0].upper()
    params = {}
    for token in tokens[1:]:
        if len(token) < 2:
            continue
        key = token[0].upper()
        try:
            params[key] = float(token[1:])
        except ValueError:
            continue
    return command, params


def _update_modes(command: str, state: dict[str, object]) -> None:
    if command == GCODE_ABSOLUTE_POSITION_COMMAND:
        state["absolute_xyz"] = True
    elif command == GCODE_RELATIVE_POSITION_COMMAND:
        state["absolute_xyz"] = False
    elif command == GCODE_ABSOLUTE_EXTRUSION_COMMAND:
        state["absolute_e"] = True
    elif command == GCODE_RELATIVE_EXTRUSION_COMMAND:
        state["absolute_e"] = False


def _apply_set_position(params: dict[str, float], state: dict[str, object]) -> None:
    position = np.asarray(state["position"], dtype=np.float32).copy()
    for index, key in enumerate(("X", "Y", "Z")):
        if key in params:
            position[index] = float(params[key])
    state["position"] = position
    if "E" in params:
        state["e"] = float(params["E"])


def _move_segment(params: dict[str, float], state: dict[str, object]) -> GCodeExtrusionSegment | None:
    start = np.asarray(state["position"], dtype=np.float32)
    end = _next_position(params, state)
    previous_e = float(state["e"])
    next_e = _next_extrusion(params, state)
    state["position"] = end
    state["e"] = next_e
    extrusion = _extrusion_delta(previous_e, next_e, params, bool(state["absolute_e"]))
    if extrusion <= GCODE_EXTRUSION_EPSILON or np.linalg.norm(end[:2] - start[:2]) <= GCODE_MIN_POSITIVE_VALUE:
        return None
    return GCodeExtrusionSegment(start.copy(), end.copy(), extrusion)


def _arc_segments(
    command: str, params: dict[str, float], state: dict[str, object], mesh_size: float | None,
) -> list[GCodeExtrusionSegment]:
    start, end, extrusion = _advance_motion(params, state)
    center = _arc_center(start, end, params, command in GCODE_CLOCKWISE_ARC_COMMANDS)
    if extrusion <= GCODE_EXTRUSION_EPSILON or center is None:
        return []
    if np.linalg.norm(start[:2] - center) <= GCODE_MIN_POSITIVE_VALUE:
        return []
    points = _arc_points(start, end, center, command in GCODE_CLOCKWISE_ARC_COMMANDS, mesh_size)
    return _extruding_segments_from_points(points, extrusion)


def _advance_motion(params: dict[str, float], state: dict[str, object]) -> tuple[np.ndarray, np.ndarray, float]:
    start = np.asarray(state["position"], dtype=np.float32)
    end = _next_position(params, state)
    previous_e = float(state["e"])
    next_e = _next_extrusion(params, state)
    state["position"] = end
    state["e"] = next_e
    return start.copy(), end.copy(), _extrusion_delta(previous_e, next_e, params, bool(state["absolute_e"]))


def _arc_center(start: np.ndarray, end: np.ndarray, params: dict[str, float], clockwise: bool) -> np.ndarray | None:
    if "I" in params or "J" in params:
        return start[:2] + np.asarray([params.get("I", 0.0), params.get("J", 0.0)], dtype=np.float32)
    if "R" in params:
        return _radius_arc_center(start, end, float(params["R"]), clockwise)
    return None


def _radius_arc_center(start: np.ndarray, end: np.ndarray, radius: float, clockwise: bool) -> np.ndarray | None:
    chord = end[:2] - start[:2]
    chord_length = float(np.linalg.norm(chord))
    if chord_length <= GCODE_MIN_POSITIVE_VALUE or abs(radius) < chord_length * 0.5:
        return None
    midpoint = (start[:2] + end[:2]) * 0.5
    normal = np.asarray([-chord[1], chord[0]], dtype=np.float32) / chord_length
    distance = float(np.sqrt(max(radius * radius - (chord_length * 0.5) ** 2, 0.0)))
    return _choose_radius_center(start, end, midpoint, normal, distance, clockwise, radius < 0.0)


def _choose_radius_center(
    start: np.ndarray,
    end: np.ndarray,
    midpoint: np.ndarray,
    normal: np.ndarray,
    distance: float,
    clockwise: bool,
    major: bool,
) -> np.ndarray:
    centers = [midpoint + normal * distance, midpoint - normal * distance]
    return min(centers, key=lambda center: _radius_center_score(start, end, center, clockwise, major))


def _radius_center_score(start: np.ndarray, end: np.ndarray, center: np.ndarray, clockwise: bool, major: bool) -> float:
    start_angle = float(np.arctan2(start[1] - center[1], start[0] - center[0]))
    end_angle = float(np.arctan2(end[1] - center[1], end[0] - center[0]))
    sweep = abs(_arc_sweep(start_angle, end_angle, clockwise))
    return abs(sweep - (1.5 * np.pi if major else 0.5 * np.pi))


def _arc_points(
    start: np.ndarray, end: np.ndarray, center: np.ndarray, clockwise: bool, mesh_size: float | None,
) -> list[np.ndarray]:
    start_angle = float(np.arctan2(start[1] - center[1], start[0] - center[0]))
    end_angle = float(np.arctan2(end[1] - center[1], end[0] - center[0]))
    sweep = _arc_sweep(start_angle, end_angle, clockwise)
    steps = max(GCODE_ARC_MIN_SEGMENTS, int(np.ceil(abs(sweep) / GCODE_ARC_MAX_SEGMENT_ANGLE_RAD)))
    radius = float(np.linalg.norm(start[:2] - center))
    if mesh_size is not None and np.isfinite(mesh_size) and mesh_size > 0.0:
        target_steps = abs(sweep) * radius / max(mesh_size, GCODE_MIN_POSITIVE_VALUE)
        steps = max(steps, int(np.ceil(min(target_steps, GCODE_ARC_MAX_SEGMENTS))))
    return [
        start,
        *[_arc_point(start, end, center, start_angle, sweep, index / steps, radius) for index in range(1, steps)],
        end,
    ]


def _arc_sweep(start_angle: float, end_angle: float, clockwise: bool) -> float:
    sweep = end_angle - start_angle
    if clockwise and sweep >= 0.0:
        sweep -= float(2.0 * np.pi)
    elif not clockwise and sweep <= 0.0:
        sweep += float(2.0 * np.pi)
    return sweep


def _arc_point(
    start: np.ndarray, end: np.ndarray, center: np.ndarray, start_angle: float, sweep: float, factor: float, radius: float,
) -> np.ndarray:
    angle = start_angle + sweep * factor
    point = np.asarray([center[0] + radius * np.cos(angle), center[1] + radius * np.sin(angle), _lerp(start[2], end[2], factor)], dtype=np.float32)
    return point


def _extruding_segments_from_points(points: list[np.ndarray], extrusion: float) -> list[GCodeExtrusionSegment]:
    segment_count = max(len(points) - 1, 1)
    segment_extrusion = extrusion / segment_count
    return [GCodeExtrusionSegment(points[index], points[index + 1], segment_extrusion) for index in range(segment_count)]


def _lerp(start: float, end: float, factor: float) -> float:
    return float(start + (end - start) * factor)


def _next_position(params: dict[str, float], state: dict[str, object]) -> np.ndarray:
    current = np.asarray(state["position"], dtype=np.float32).copy()
    absolute = bool(state["absolute_xyz"])
    for index, key in enumerate(("X", "Y", "Z")):
        if key not in params:
            continue
        current[index] = float(params[key]) if absolute else current[index] + float(params[key])
    return current


def _next_extrusion(params: dict[str, float], state: dict[str, object]) -> float:
    if "E" not in params:
        return float(state["e"])
    value = float(params["E"])
    return value if bool(state["absolute_e"]) else float(state["e"]) + value


def _extrusion_delta(previous_e: float, next_e: float, params: dict[str, float], absolute_e: bool) -> float:
    if "E" not in params:
        return 0.0
    return next_e - previous_e if absolute_e else float(params["E"])


def _continuous_paths(segments: list[GCodeExtrusionSegment]) -> list[list[GCodeExtrusionSegment]]:
    paths: list[list[GCodeExtrusionSegment]] = []
    current: list[GCodeExtrusionSegment] = []
    for segment in segments:
        if current and not _connected_segments(current[-1], segment):
            paths.append(current)
            current = []
        current.append(segment)
    if current:
        paths.append(current)
    return paths


def _connected_segments(first: GCodeExtrusionSegment, second: GCodeExtrusionSegment) -> bool:
    return bool(np.linalg.norm(first.end - second.start) <= GCODE_MIN_POSITIVE_VALUE * 10.0)


def _append_path_bead(
    vertices: list[list[float]],
    faces: list[list[int]],
    path: list[GCodeExtrusionSegment],
    layer_thickness: float,
    nozzle_diameter: float,
) -> None:
    points = _path_points(path)
    if len(points) < 2:
        return
    base = len(vertices)
    for index, point in enumerate(points):
        offset = _path_offset(points, index, nozzle_diameter)
        bottom = float(point[2]) - layer_thickness * 0.5
        top = float(point[2]) + layer_thickness * 0.5
        vertices.extend(_bead_section_vertices(point, offset, bottom, top))
    faces.extend(_path_bead_faces(base, len(points)))


def _path_points(path: list[GCodeExtrusionSegment]) -> list[np.ndarray]:
    return [path[0].start.copy(), *[segment.end.copy() for segment in path]]


def _path_offset(points: list[np.ndarray], index: int, nozzle_diameter: float) -> np.ndarray:
    directions = []
    if index > 0:
        directions.append(_unit_direction(points[index - 1], points[index]))
    if index < len(points) - 1:
        directions.append(_unit_direction(points[index], points[index + 1]))
    normal = _section_normal(directions)
    return normal * (nozzle_diameter * 0.5)


def _unit_direction(start: np.ndarray, end: np.ndarray) -> np.ndarray:
    direction = end[:2] - start[:2]
    length = float(np.linalg.norm(direction))
    if length <= GCODE_MIN_POSITIVE_VALUE:
        return np.asarray([0.0, 0.0], dtype=np.float32)
    return np.asarray(direction / length, dtype=np.float32)


def _section_normal(directions: list[np.ndarray]) -> np.ndarray:
    normals = [np.asarray([-direction[1], direction[0]], dtype=np.float32) for direction in directions if np.linalg.norm(direction) > GCODE_MIN_POSITIVE_VALUE]
    if not normals:
        return np.asarray([0.0, 1.0], dtype=np.float32)
    normal = np.sum(normals, axis=0)
    length = float(np.linalg.norm(normal))
    if length <= GCODE_MIN_POSITIVE_VALUE:
        return normals[-1]
    return np.asarray(normal / length, dtype=np.float32)


def _bead_section_vertices(point: np.ndarray, offset: np.ndarray, bottom: float, top: float) -> list[list[float]]:
    left = point[:2] + offset
    right = point[:2] - offset
    return [
        [left[0], left[1], bottom],
        [right[0], right[1], bottom],
        [left[0], left[1], top],
        [right[0], right[1], top],
    ]


def _path_bead_faces(base: int, point_count: int) -> list[list[int]]:
    faces = []
    for index in range(point_count - 1):
        a = base + index * 4
        b = base + (index + 1) * 4
        faces.extend(_bead_span_faces(a, b))
    faces.extend(_bead_cap_faces(base, base + (point_count - 1) * 4))
    return faces


def _bead_span_faces(a: int, b: int) -> list[list[int]]:
    return [
        [a + 0, a + 1, b + 1],
        [a + 0, b + 1, b + 0],
        [a + 2, b + 2, b + 3],
        [a + 2, b + 3, a + 3],
        [a + 0, b + 0, b + 2],
        [a + 0, b + 2, a + 2],
        [a + 1, a + 3, b + 3],
        [a + 1, b + 3, b + 1],
    ]


def _bead_cap_faces(first: int, last: int) -> list[list[int]]:
    return [
        [first + 0, first + 2, first + 3],
        [first + 0, first + 3, first + 1],
        [last + 0, last + 1, last + 3],
        [last + 0, last + 3, last + 2],
    ]


def _metrics(
    vertices: np.ndarray,
    faces: np.ndarray,
    segments: list[GCodeExtrusionSegment],
    layer_thickness: float,
    nozzle_diameter: float,
) -> dict[str, float | int | bool]:
    from services.streamed_mesh_geometry import surface_area

    return {
        "enabled": bool(vertices.size),
        "layer_thickness": float(layer_thickness),
        "nozzle_diameter": float(nozzle_diameter),
        "layer_count": _layer_count(segments),
        "path_count": len(segments),
        "surface_area": surface_area(vertices, faces),
    }


def _layer_count(segments: list[GCodeExtrusionSegment]) -> int:
    return len({round(float(segment.end[2]), 6) for segment in segments})


def _model(path: str | Path, vertices: np.ndarray, faces: np.ndarray, metrics: dict) -> GeneratedModel:
    grid_min, grid_max = _bounds(vertices)
    profile = {"gcode_fdm": dict(metrics), "source_file": str(path)}
    return GeneratedModel(
        vertices=vertices,
        faces=faces,
        stats=MeshStats(0.0, 0.0, 0.0, float(metrics.get("surface_area", 0.0) or 0.0)),
        thickness_field=0.0,
        visualization_field=None,
        visualization_label="",
        title=f"G-Code FDM: {Path(path).name}",
        description="FDM toolpath mesh imported from G-code.",
        profile=profile,
        grid_min=grid_min,
        grid_max=grid_max,
        grid_shape=(1, 1, 1),
    )


def _bounds(vertices: np.ndarray) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    if vertices.size == 0:
        empty = (0.0, 0.0, 0.0)
        return empty, empty
    return tuple(float(v) for v in np.min(vertices, axis=0)), tuple(float(v) for v in np.max(vertices, axis=0))


def _positive(value: float, default: float) -> float:
    return max(float(value or default), GCODE_MIN_POSITIVE_VALUE)
