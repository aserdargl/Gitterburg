"""Feature-aware selection for triangulated Texture Studio meshes."""

from __future__ import annotations

from collections import defaultdict, deque

import numpy as np

from core.rust_backend import RustGridBackend


_RUST_FEATURE_BACKEND = RustGridBackend()


def select_feature_surface(mesh, seed_cell_id: int, angle_degrees: float) -> set[int]:
    """Return faces connected to the seed without crossing sharp feature edges."""
    faces = np.asarray(mesh.regular_faces, dtype=np.int64)
    if seed_cell_id < 0 or seed_cell_id >= len(faces):
        return set()
    normals = _face_normals(np.asarray(mesh.points, dtype=float), faces)
    minimum_dot = float(np.cos(np.deg2rad(angle_degrees)))
    selected = _RUST_FEATURE_BACKEND.select_smooth_faces(
        faces, normals, seed_cell_id, minimum_dot,
    )
    if selected is not None:
        return set(int(index) for index in selected)
    return _collect_smooth_faces(seed_cell_id, normals, _face_adjacency(faces), minimum_dot)


def _face_normals(points: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Calculate one normalized normal vector per triangle."""
    triangles = points[faces]
    normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    lengths = np.linalg.norm(normals, axis=1, keepdims=True)
    return normals / np.maximum(lengths, np.finfo(float).eps)


def _face_adjacency(faces: np.ndarray) -> dict[int, set[int]]:
    """Map each triangle to its edge-sharing neighbors."""
    edge_faces: dict[tuple[int, int], list[int]] = defaultdict(list)
    for face_id, face in enumerate(faces):
        for edge in _triangle_edges(face):
            edge_faces[edge].append(face_id)
    return _neighbor_map(edge_faces)


def _triangle_edges(face: np.ndarray) -> tuple[tuple[int, int], ...]:
    """Return the three canonical edge keys for a triangle."""
    return tuple(tuple(sorted((int(face[index]), int(face[(index + 1) % 3])))) for index in range(3))


def _neighbor_map(edge_faces: dict[tuple[int, int], list[int]]) -> dict[int, set[int]]:
    """Build the symmetric triangle-neighbor map from shared edges."""
    neighbors: dict[int, set[int]] = defaultdict(set)
    for face_ids in edge_faces.values():
        for face_id in face_ids:
            neighbors[face_id].update(other for other in face_ids if other != face_id)
    return neighbors


def _collect_smooth_faces(seed: int, normals: np.ndarray, neighbors: dict[int, set[int]], minimum_dot: float) -> set[int]:
    """Traverse only across edges whose adjacent face normals meet the threshold."""
    selected, pending = {seed}, deque([seed])
    while pending:
        current = pending.popleft()
        for neighbor in neighbors.get(current, set()):
            if neighbor not in selected and float(np.dot(normals[current], normals[neighbor])) >= minimum_dot:
                selected.add(neighbor)
                pending.append(neighbor)
    return selected
