"""Close streamed-mesh seams without collapsing nearby physical surfaces."""

from __future__ import annotations

import numpy as np

from core.generated_mesh_cleanup import clean_generated_mesh

from core.rust_backend import RustGridBackend
from core.mesh_extraction_constants import (
    STREAMED_VERTEX_WELD_MAX_TOLERANCE_MM,
    STREAMED_VERTEX_WELD_TOLERANCE_FACTOR,
)

_RUST_MESH_BACKEND = RustGridBackend()


def stitch_streamed_mesh(
    vertices: np.ndarray,
    faces: np.ndarray,
    spacing_mm: float,
    tolerance_mm: float | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Merge near-coincident slab seams and return a clean compact mesh."""
    if len(vertices) == 0 or len(faces) == 0:
        return vertices, faces
    tolerance = _weld_tolerance(spacing_mm) if tolerance_mm is None else tolerance_mm
    rust_mesh = _RUST_MESH_BACKEND.weld_vertices_by_tolerance(
        vertices, faces, tolerance,
    )
    if rust_mesh is not None:
        return clean_generated_mesh(*rust_mesh)
    from scipy.spatial import cKDTree

    pairs = cKDTree(vertices).query_pairs(tolerance, output_type="ndarray")
    representatives = _union_representatives(len(vertices), pairs)
    stitched_faces = representatives[faces].astype(np.int32, copy=False)
    return clean_generated_mesh(*_compact_mesh(vertices, _clean_faces(stitched_faces)))
def _weld_tolerance(spacing_mm: float) -> float:
    scaled = abs(float(spacing_mm)) * STREAMED_VERTEX_WELD_TOLERANCE_FACTOR
    return min(scaled, STREAMED_VERTEX_WELD_MAX_TOLERANCE_MM)


def _union_representatives(count: int, pairs: np.ndarray) -> np.ndarray:
    parents = np.arange(count, dtype=np.int32)
    for first, second in pairs:
        _union(parents, int(first), int(second))
    for index in range(count):
        parents[index] = _find(parents, index)
    return parents


def _union(parents: np.ndarray, first: int, second: int) -> None:
    first_root = _find(parents, first)
    second_root = _find(parents, second)
    if first_root != second_root:
        parents[second_root] = first_root


def _find(parents: np.ndarray, index: int) -> int:
    while parents[index] != index:
        parents[index] = parents[parents[index]]
        index = int(parents[index])
    return index


def _clean_faces(faces: np.ndarray) -> np.ndarray:
    non_degenerate = faces[_non_degenerate_mask(faces)]
    canonical = np.sort(non_degenerate, axis=1)
    _, unique_indices = np.unique(canonical, axis=0, return_index=True)
    return non_degenerate[np.sort(unique_indices)]


def _non_degenerate_mask(faces: np.ndarray) -> np.ndarray:
    return (
        (faces[:, 0] != faces[:, 1])
        & (faces[:, 1] != faces[:, 2])
        & (faces[:, 2] != faces[:, 0])
    )


def _compact_mesh(
    vertices: np.ndarray,
    faces: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    used_vertices, compact_faces = np.unique(faces, return_inverse=True)
    return vertices[used_vertices], compact_faces.reshape(-1, 3).astype(np.int32)
