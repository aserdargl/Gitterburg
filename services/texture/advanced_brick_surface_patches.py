"""Sharp-edge patch extraction for globally aligned brick patterns."""

from __future__ import annotations

import numpy as np


PATCH_NORMAL_COSINE = 0.95


def planar_surface_patches(mesh) -> list:
    """Return connected surface patches separated only by sharp edges."""
    faces = np.asarray(mesh.faces).reshape(-1, 4)[:, 1:]
    normals = np.asarray(mesh.face_normals, dtype=float)
    adjacency = _smooth_adjacency(faces, normals)
    return [_extract_patch(mesh, indices) for indices in _connected_groups(adjacency)]


def is_planar_patch(mesh) -> bool:
    """Return whether a patch has a real planar corner for local anchoring."""
    normals = np.asarray(mesh.face_normals, dtype=float)
    return bool(np.all(normals @ normals[0] >= PATCH_NORMAL_COSINE))


def _smooth_adjacency(faces: np.ndarray, normals: np.ndarray) -> list[set[int]]:
    """Connect triangle pairs whose shared edge is not a sharp crease."""
    adjacency = [set() for _ in faces]
    edge_faces: dict[tuple[int, int], list[int]] = {}
    for index, face in enumerate(faces):
        for edge in _triangle_edges(face):
            edge_faces.setdefault(edge, []).append(index)
    for neighbours in edge_faces.values():
        _connect_smooth_neighbours(adjacency, normals, neighbours)
    return adjacency


def _triangle_edges(face: np.ndarray) -> tuple[tuple[int, int], ...]:
    """Return normalized undirected edges for one triangle."""
    return tuple(tuple(sorted((int(face[index]), int(face[(index + 1) % 3])))) for index in range(3))


def _connect_smooth_neighbours(adjacency: list[set[int]], normals: np.ndarray, neighbours: list[int]) -> None:
    """Connect the two faces on an edge when their normals remain smooth."""
    if len(neighbours) != 2:
        return
    first, second = neighbours
    if np.dot(normals[first], normals[second]) >= PATCH_NORMAL_COSINE:
        adjacency[first].add(second)
        adjacency[second].add(first)


def _connected_groups(adjacency: list[set[int]]) -> list[list[int]]:
    """Return every connected group from the smooth-edge adjacency graph."""
    remaining = set(range(len(adjacency)))
    groups = []
    while remaining:
        pending = [remaining.pop()]
        group = []
        while pending:
            index = pending.pop()
            group.append(index)
            neighbours = adjacency[index] & remaining
            remaining.difference_update(neighbours)
            pending.extend(neighbours)
        groups.append(group)
    return groups


def _extract_patch(mesh, indices: list[int]):
    """Extract one triangle group as a surface mesh."""
    return mesh.extract_cells(indices).extract_surface(algorithm="dataset_surface").triangulate()
