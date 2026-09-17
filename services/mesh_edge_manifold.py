from __future__ import annotations

import numpy as np
from core.mesh_edge_incidence import unique_edge_counts


def has_nonmanifold_edges(faces: np.ndarray) -> bool:
    """Return whether any undirected edge belongs to more than two faces."""
    if len(faces) == 0:
        return False
    edges = np.concatenate(
        (faces[:, (0, 1)], faces[:, (1, 2)], faces[:, (2, 0)]),
    )
    _unique, counts = unique_edge_counts(edges)
    return bool(np.any(counts > 2))
