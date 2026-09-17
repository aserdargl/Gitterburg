"""Remove zero-area extraction artifacts from generated meshes only."""

import numpy as np

from core.rust_backend import RustGridBackend
from core.triangle_geometry import zero_area_triangle_mask
from core.mesh_vertex_indexing import weld_exact_mesh_vertices

_RUST_CLEANUP_BACKEND = RustGridBackend()


def clean_generated_mesh(vertices: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Remove exact zero-area faces and weld exact coordinates without moving points."""
    cleaned_vertices, cleaned_faces, _ = clean_generated_mesh_with_topology(vertices, faces)
    return cleaned_vertices, cleaned_faces


def clean_generated_mesh_with_topology(
    vertices: np.ndarray,
    faces: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, bool | None]:
    """Clean a generated mesh and return an optional native recovery decision."""
    native = _RUST_CLEANUP_BACKEND.clean_generated_mesh(vertices, faces)
    if native is not None:
        return native
    cleaned_vertices, cleaned_faces = _clean_generated_mesh_numpy(vertices, faces)
    return cleaned_vertices, cleaned_faces, None


def _clean_generated_mesh_numpy(
    vertices: np.ndarray,
    faces: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    if not len(faces):
        return vertices, faces
    degenerate = zero_area_triangle_mask(vertices, faces)
    if not np.any(degenerate):
        return vertices, faces
    indexed, remapped = weld_exact_mesh_vertices(vertices, faces[~degenerate])
    used, compact = np.unique(remapped, return_inverse=True)
    return indexed[used], compact.reshape(remapped.shape).astype(faces.dtype, copy=False)
