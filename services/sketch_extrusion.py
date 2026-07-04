from __future__ import annotations

import numpy as np

from services.sketch_mesh_constants import (
    SKETCH_MIN_HEIGHT_MM,
    SKETCH_MIN_PROFILE_AREA_MM2,
    SKETCH_MIN_PROFILE_POINTS,
)
from services.sketch_profile import SketchProfile, profile_area


def build_extruded_profile_mesh(profile: SketchProfile, height_mm: float) -> tuple[np.ndarray, np.ndarray]:
    """Build a triangle mesh by extruding a closed 2D profile along Z."""
    clean_profile = _validated_profile(profile)
    height = _validated_height(height_mm)
    vertices = _profile_vertices(clean_profile, height)
    return vertices, _profile_faces(len(clean_profile.points))


def _validated_profile(profile: SketchProfile) -> SketchProfile:
    points = profile.normalized().points
    if len(points) < SKETCH_MIN_PROFILE_POINTS:
        raise ValueError("Sketch profile needs at least three points.")
    if profile_area(points) <= SKETCH_MIN_PROFILE_AREA_MM2:
        raise ValueError("Sketch profile area is too small.")
    return SketchProfile(profile.name, points)


def _validated_height(height_mm: float) -> float:
    height = float(height_mm)
    if height < SKETCH_MIN_HEIGHT_MM:
        raise ValueError("Extrude height is too small.")
    return height


def _profile_vertices(profile: SketchProfile, height: float) -> np.ndarray:
    bottom = [[x, y, 0.0] for x, y in profile.points]
    top = [[x, y, height] for x, y in profile.points]
    return np.asarray(bottom + top, dtype=np.float32)


def _profile_faces(count: int) -> np.ndarray:
    faces = _cap_faces(count, top=False) + _cap_faces(count, top=True)
    faces.extend(_side_faces(index, count) for index in range(count))
    return np.asarray(_flatten_faces(faces), dtype=np.int32)


def _cap_faces(count: int, *, top: bool) -> list[tuple[int, int, int]]:
    offset = count if top else 0
    return [_cap_face(offset, index, top) for index in range(1, count - 1)]


def _cap_face(offset: int, index: int, top: bool) -> tuple[int, int, int]:
    return (offset, offset + index, offset + index + 1) if top else (0, index + 1, index)


def _side_faces(index: int, count: int) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    next_index = (index + 1) % count
    return ((index, next_index, count + next_index), (index, count + next_index, count + index))


def _flatten_faces(face_groups: list) -> list[tuple[int, int, int]]:
    return [face for group in face_groups for face in (group if isinstance(group[0], tuple) else [group])]

