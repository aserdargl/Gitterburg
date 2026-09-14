"""Remove zero-area extraction artifacts from generated meshes only."""

import numpy as np

from core.triangle_geometry import zero_area_triangle_mask
from core.mesh_vertex_indexing import weld_exact_mesh_vertices


def clean_generated_mesh(vertices: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Remove exact zero-area faces and weld exact coordinates without moving points."""
    if not len(faces):
        return vertices, faces
    degenerate = zero_area_triangle_mask(vertices, faces)
    if not np.any(degenerate):
        return vertices, faces
    indexed, remapped = weld_exact_mesh_vertices(vertices, faces[~degenerate])
    used, compact = np.unique(remapped, return_inverse=True)
    return indexed[used], compact.reshape(remapped.shape).astype(faces.dtype, copy=False)
