"""Triangle orientation helpers for browser preview meshes."""

from __future__ import annotations

import numpy as np

from core.rust_backend import RustGridBackend

_RUST_MESH_BACKEND = RustGridBackend()


def outward_faces(vertices: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Return triangle faces with outward winding for a closed solid mesh."""
    rust_faces = _RUST_MESH_BACKEND.outward_faces(vertices, faces)
    if rust_faces is not None:
        return rust_faces
    return _outward_faces_numpy(vertices, faces)


def _outward_faces_numpy(vertices: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Preserve the NumPy orientation fallback."""
    if faces.size == 0 or _signed_six_volume(vertices, faces) >= 0.0:
        return faces
    return faces[:, (0, 2, 1)]


def _signed_six_volume(vertices: np.ndarray, faces: np.ndarray) -> float:
    triangles = vertices[faces]
    cross_products = np.cross(triangles[:, 1], triangles[:, 2])
    return float(np.sum(triangles[:, 0] * cross_products))
