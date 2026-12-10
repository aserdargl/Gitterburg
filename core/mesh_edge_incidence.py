"""Count undirected integer edges without slow structured-array sorting."""

import numpy as np

from core.mesh_edge_constants import EDGE_VERTEX_BITS, EDGE_VERTEX_MASK, EDGE_WIDTH
from core.rust_backend import RustGridBackend

_RUST_EDGES = RustGridBackend()


def unique_edge_counts(edges: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return lexicographically ordered edges and exact incidence counts without mutation."""
    if not edges.size:
        canonical = np.sort(edges, axis=1)
        return canonical.reshape(-1, EDGE_WIDTH), np.empty(0, dtype=np.intp)
    if not _can_pack(edges):
        return np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    packed_counts = None
    if edges.ndim == 2 and edges.shape[1] == EDGE_WIDTH:
        packed_counts = _RUST_EDGES.packed_edge_counts(edges)
    if packed_counts is None:
        canonical = np.sort(edges, axis=1)
        packed = canonical[:, 0].astype(np.uint64)
        packed <<= EDGE_VERTEX_BITS
        packed |= canonical[:, 1].astype(np.uint64)
        packed_counts = np.unique(packed, return_counts=True)
    keys, counts = packed_counts
    unique = np.empty((len(keys), EDGE_WIDTH), dtype=edges.dtype)
    unique[:, 0] = keys >> EDGE_VERTEX_BITS
    unique[:, 1] = keys & EDGE_VERTEX_MASK
    return unique, counts


def _can_pack(edges: np.ndarray) -> bool:
    return (np.issubdtype(edges.dtype, np.integer)
            and int(edges.min()) >= 0 and int(edges.max()) <= EDGE_VERTEX_MASK)

