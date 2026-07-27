"""Selected-face linear subdivision for Texture Studio meshes."""

from __future__ import annotations

import numpy as np
import pyvista as pv

from core.rust_backend import RustGridBackend, SubdivisionTuple


_RUST_SUBDIVISION_BACKEND = RustGridBackend()


def subdivide_selected_faces(mesh, selected_face_indices):
    """Split selected triangles into four children and return their new ids."""
    if not selected_face_indices:
        return mesh.copy(), set()
    triangle_mesh = mesh.triangulate()
    result = _native_subdivision(triangle_mesh, selected_face_indices)
    if result is None:
        result = _python_subdivision(triangle_mesh, selected_face_indices)
    return _subdivision_mesh(result)


def _native_subdivision(mesh, selected_face_indices) -> SubdivisionTuple | None:
    return _RUST_SUBDIVISION_BACKEND.subdivide_triangles(
        np.asarray(mesh.points, dtype=np.float32),
        np.asarray(mesh.regular_faces, dtype=np.int32),
        sorted(int(index) for index in selected_face_indices),
    )


def _python_subdivision(mesh, selected_face_indices) -> SubdivisionTuple:
    points = [np.asarray(point, dtype=np.float32) for point in mesh.points]
    faces: list[list[int]] = []
    selected: list[int] = []
    midpoints: dict[tuple[int, int], int] = {}
    for face_index, face in enumerate(np.asarray(mesh.regular_faces, dtype=np.int32)):
        _append_face(face_index, face, selected_face_indices, points, faces, selected, midpoints)
    return np.asarray(points, np.float32), np.asarray(faces, np.int32), np.asarray(selected, np.int64)


def _append_face(face_index, face, selected_faces, points, faces, selected, midpoints) -> None:
    if face_index not in selected_faces:
        faces.append([int(value) for value in face])
        return
    midpoint_ids = [_midpoint(face[index], face[(index + 1) % 3], points, midpoints) for index in range(3)]
    start = len(faces)
    faces.extend(_child_faces(face, midpoint_ids))
    selected.extend(range(start, start + 4))


def _midpoint(left, right, points, midpoints) -> int:
    key = tuple(sorted((int(left), int(right))))
    if key in midpoints:
        return midpoints[key]
    midpoints[key] = len(points)
    points.append((points[key[0]] + points[key[1]]) * np.float32(0.5))
    return midpoints[key]


def _child_faces(face, midpoint_ids) -> list[list[int]]:
    a, b, c = (int(value) for value in face)
    ab, bc, ca = midpoint_ids
    return [[a, ab, ca], [b, bc, ab], [c, ca, bc], [ab, bc, ca]]


def _subdivision_mesh(result: SubdivisionTuple):
    points, faces, selected = result
    padded_faces = np.column_stack((np.full(len(faces), 3, dtype=np.int32), faces)).ravel()
    mesh = pv.PolyData(points, padded_faces)
    mesh.compute_normals(cell_normals=False, point_normals=True, inplace=True)
    return mesh, set(int(index) for index in selected)
