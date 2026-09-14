"""Index exactly equal mesh coordinates without proximity rounding."""

import numpy as np


def weld_exact_mesh_vertices(vertices: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Share vertex indices only when all stored coordinates are exactly equal."""
    canonical = np.ascontiguousarray(vertices + 0.0)
    keys = canonical.view(np.dtype((np.void, canonical.dtype.itemsize * canonical.shape[1]))).ravel()
    _, first, inverse = np.unique(keys, return_index=True, return_inverse=True)
    return vertices[first], inverse.reshape(-1)[faces].astype(faces.dtype, copy=False)

