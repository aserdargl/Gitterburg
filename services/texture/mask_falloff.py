"""Boundary-safe falloff weights for selected texture surfaces."""

from __future__ import annotations

from typing import Iterable

import numpy as np
from core.mesh_edge_incidence import unique_edge_counts

from services.texture.face_selection import valid_face_indices


def selected_vertex_weights(
    mesh, face_indices: Iterable[int], smooth_rings: int, allow_boundary_fallback: bool = False
) -> tuple[np.ndarray, np.ndarray]:
    """Return selected vertices and weights that remain zero on patch boundaries."""
    selected = valid_face_indices(mesh, face_indices)
    if not selected:
        return np.empty(0, dtype=np.int64), np.empty(0, dtype=float)
    all_triangles = np.asarray(mesh.faces).reshape(-1, 4)[:, 1:]
    triangles = all_triangles[sorted(selected)]
    vertices, weights = _falloff_weights(triangles, max(1, int(smooth_rings)))
    # A vertex can touch an unselected face even without a shared boundary edge.
    # Pin every such vertex, including in coarse-patch fallback mode.
    shared = np.zeros(len(vertices), dtype=bool)
    if len(selected) < len(all_triangles):
        unselected = np.ones(len(all_triangles), dtype=bool)
        unselected[list(selected)] = False
        used_by_unselected = np.zeros(mesh.n_points, dtype=bool)
        used_by_unselected[all_triangles[unselected]] = True
        shared = used_by_unselected[vertices]
        weights[shared] = 0.0
    movable = weights > 0.0
    if np.any(movable) or not allow_boundary_fallback:
        return vertices[movable], weights[movable]
    return vertices[~shared], np.ones(np.count_nonzero(~shared), dtype=float)


def _falloff_weights(triangles: np.ndarray, rings: int) -> tuple[np.ndarray, np.ndarray]:
    vertices = np.unique(triangles)
    boundary = _boundary_vertices(triangles)
    if len(boundary) == 0:
        return vertices, np.ones(len(vertices), dtype=float)
    edges = _local_edges(triangles, vertices)
    weights = np.ones(len(vertices), dtype=float)
    frontier = np.zeros(len(vertices), dtype=bool)
    frontier[np.searchsorted(vertices, boundary)] = True
    weights[frontier] = 0.0
    _propagate_weights(edges, frontier, weights, rings)
    return vertices, weights


def _local_edges(triangles: np.ndarray, vertices: np.ndarray) -> np.ndarray:
    edges = np.concatenate((triangles[:, :2], triangles[:, 1:], triangles[:, ::2]))
    return np.searchsorted(vertices, edges)


def _propagate_weights(edges: np.ndarray, frontier: np.ndarray, weights: np.ndarray, rings: int) -> None:
    visited = frontier.copy()
    for distance in range(1, rings):
        touching = np.any(frontier[edges], axis=1)
        next_vertices = np.unique(edges[touching])
        next_vertices = next_vertices[~visited[next_vertices]]
        if len(next_vertices) == 0:
            return
        frontier[:] = False
        frontier[next_vertices] = True
        visited[next_vertices] = True
        fraction = distance / rings
        weights[next_vertices] = fraction * fraction * (3.0 - 2.0 * fraction)


def _boundary_vertices(triangles: np.ndarray) -> np.ndarray:
    edges = np.concatenate((triangles[:, :2], triangles[:, 1:], triangles[:, ::2]))
    unique_edges, counts = unique_edge_counts(edges)
    return np.unique(unique_edges[counts == 1]).astype(np.int64)
