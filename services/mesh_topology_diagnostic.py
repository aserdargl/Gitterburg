"""Inspect stored triangle connectivity without changing geometry."""

import numpy as np

from core.triangle_geometry import zero_area_triangle_mask
from core.mesh_edge_incidence import unique_edge_counts
from services.mesh_diagnostic_constants import (
    MESH_DIAGNOSTIC_SAMPLE_LIMIT, MESH_TRIANGLE_WIDTH, MESH_MANIFOLD_EDGE_INCIDENCE,
)


def mesh_topology_diagnostic(vertices: np.ndarray, faces: np.ndarray) -> dict:
    """Return original-index degeneracy and edge incidence counts and samples."""
    if not _valid_arrays(vertices, faces):
        return {"invalid_arrays": True}
    degenerate = np.flatnonzero(zero_area_triangle_mask(vertices, faces))
    edges = faces[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
    edges, counts = unique_edge_counts(edges)
    return {
        "zero_area_faces": int(len(degenerate)),
        "zero_area_face_ids": degenerate[:MESH_DIAGNOSTIC_SAMPLE_LIMIT].tolist(),
        **_edge_diagnostic("boundary", edges[counts == 1], vertices),
        **_edge_diagnostic("nonmanifold", edges[counts > MESH_MANIFOLD_EDGE_INCIDENCE], vertices),
    }


def _valid_arrays(vertices, faces):
    return (
        vertices.ndim == faces.ndim == 2
        and vertices.shape[1] == faces.shape[1] == MESH_TRIANGLE_WIDTH
        and np.issubdtype(faces.dtype, np.integer)
        and np.all(np.isfinite(vertices))
        and np.all((faces >= 0) & (faces < len(vertices)))
    )


def _edge_diagnostic(label, edges, vertices):
    sample = edges[:MESH_DIAGNOSTIC_SAMPLE_LIMIT]
    return {f"{label}_edges": int(len(edges)), f"{label}_edge_ids": sample.tolist(),
            f"{label}_edge_coordinates": vertices[sample].tolist()}
