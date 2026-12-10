"""Physical metrics for a zero-thickness TPMS surface."""

from __future__ import annotations

import numpy as np

from core.analysis import MeshStats


def calculate_tpms_surface_stats(
    vertices: np.ndarray, faces: np.ndarray, include_surface_area: bool,
) -> MeshStats:
    """Return zero material volume with the triangle manifold area."""
    area = 0.0
    if include_surface_area and len(vertices) and len(faces):
        from services.streamed_mesh_geometry import surface_area

        area = surface_area(vertices, faces)
    return MeshStats(
        relative_density=0.0,
        porosity=1.0,
        solid_volume=0.0,
        surface_area=area,
    )

