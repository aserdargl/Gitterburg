"""Texture Studio face-index validation."""

from numbers import Integral
from typing import Iterable

import numpy as np


def valid_face_indices(mesh, face_indices: Iterable[int]) -> set[int]:
    """Return only integer face ids that exist on the supplied mesh."""
    cell_count = max(0, int(getattr(mesh, "n_cells", 0)))
    return {
        int(face_id)
        for face_id in face_indices
        if isinstance(face_id, Integral) and 0 <= int(face_id) < cell_count
    }


def selected_surface_mesh(mesh, face_indices: Iterable[int]):
    """Return selected source triangles without generating replacement topology."""
    selected = valid_face_indices(mesh, face_indices)
    if not selected:
        raise ValueError("Select one or more surface faces first.")
    cells = mesh.extract_cells(sorted(selected))
    return cells.extract_surface(algorithm="dataset_surface").triangulate()


def interior_selected_vertex_indices(mesh, face_indices: Iterable[int]) -> np.ndarray:
    """Return selected vertices excluding the selected patch boundary."""
    selected = valid_face_indices(mesh, face_indices)
    if not selected:
        return np.empty(0, dtype=np.int64)
    triangles = np.asarray(mesh.faces).reshape(-1, 4)[:, 1:]
    selected_triangles = triangles[sorted(selected)]
    boundary = _boundary_vertex_indices(selected_triangles)
    return np.setdiff1d(np.unique(selected_triangles), boundary)


def movable_selected_vertex_indices(mesh, face_indices: Iterable[int]) -> np.ndarray:
    """Return interior points or a coarse-mesh boundary fallback."""
    interior = interior_selected_vertex_indices(mesh, face_indices)
    if len(interior) > 0:
        return interior
    selected = valid_face_indices(mesh, face_indices)
    triangles = np.asarray(mesh.faces).reshape(-1, 4)[:, 1:]
    return np.unique(triangles[sorted(selected)]) if selected else np.empty(0, dtype=np.int64)


def _boundary_vertex_indices(triangles: np.ndarray) -> np.ndarray:
    """Return vertices on edges used by only one selected triangle."""
    edges = np.concatenate((triangles[:, :2], triangles[:, 1:], triangles[:, ::2]))
    canonical_edges = np.sort(edges, axis=1)
    unique_edges, counts = np.unique(canonical_edges, axis=0, return_counts=True)
    return np.unique(unique_edges[counts == 1])
