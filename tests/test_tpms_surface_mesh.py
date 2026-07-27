from __future__ import annotations

import numpy as np

from core.tpms_surface_mesh import extract_tpms_surface_mesh


def test_curved_boundary_clips_surface_without_adding_a_cap() -> None:
    """Clipping must leave a boundary curve instead of closing a material phase."""
    axis = np.linspace(0.0, 4.0, 25, dtype=np.float32)
    real_x, real_y, real_z = np.meshgrid(axis, axis, axis, indexing="ij")
    surface_field = real_x - 2.0
    boundary_field = _sphere_field(real_x, real_y, real_z)
    vertices, faces = extract_tpms_surface_mesh(
        surface_field, boundary_field, real_x, real_y, real_z,
    )
    assert len(faces) > 0
    assert _open_edge_count(faces) > 0
    assert np.max(_vertex_sphere_field(vertices)) < 1e-5


def _sphere_field(
    real_x: np.ndarray, real_y: np.ndarray, real_z: np.ndarray,
) -> np.ndarray:
    return np.sqrt((real_x - 2.0) ** 2 + (real_y - 2.0) ** 2 + (real_z - 2.0) ** 2) - 1.5


def _vertex_sphere_field(vertices: np.ndarray) -> np.ndarray:
    centered = vertices - np.asarray([2.0, 2.0, 2.0], dtype=np.float32)
    return np.linalg.norm(centered, axis=1) - 1.5


def _open_edge_count(faces: np.ndarray) -> int:
    edges = np.concatenate((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]))
    edges = np.sort(edges, axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    return int(np.count_nonzero(counts == 1))

