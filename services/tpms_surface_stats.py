"""Physical metrics for a zero-thickness TPMS surface."""

from __future__ import annotations

import numpy as np

from core.analysis import MeshStats


def calculate_tpms_surface_stats(
    vertices: np.ndarray, faces: np.ndarray, include_surface_area: bool,
) -> MeshStats:
    """Return zero material volume with the triangle manifold area."""
    surface_area = _surface_area(vertices, faces) if include_surface_area else 0.0
    return MeshStats(
        relative_density=0.0,
        porosity=1.0,
        solid_volume=0.0,
        surface_area=surface_area,
    )


def _surface_area(vertices: np.ndarray, faces: np.ndarray) -> float:
    if len(vertices) == 0 or len(faces) == 0:
        return 0.0
    edge_a = vertices[faces[:, 1]] - vertices[faces[:, 0]]
    edge_b = vertices[faces[:, 2]] - vertices[faces[:, 0]]
    cross = np.cross(edge_a, edge_b)
    return float(0.5 * np.linalg.norm(cross, axis=1).sum())

