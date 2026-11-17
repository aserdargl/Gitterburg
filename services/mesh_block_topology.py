"""Pure block topology and ordered geometry reductions for validation workers."""

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from services.model_service_fields import _raise_if_cancelled


def measure_block(data, cancel_check, batch_rows):
    from services.tpms_morph_mesh import _signed_mesh_volume

    vertices, faces, ids, shared = data
    _raise_if_cancelled(cancel_check)
    areas, degenerate = [], 0
    for start in range(0, len(faces), batch_rows):
        _raise_if_cancelled(cancel_check)
        triangles = vertices[faces[start:start + batch_rows]]
        cross = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
        local = .5 * np.linalg.norm(cross, axis=1)
        areas.append(float(local.sum()))
        degenerate += int(np.count_nonzero(local <= 1e-14))
    volume = _signed_mesh_volume(vertices, faces)
    if not len(faces):
        return volume, areas, degenerate, None
    directed = faces[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
    low = np.minimum(directed[:, 0], directed[:, 1]).astype(np.uint64)
    high = np.maximum(directed[:, 0], directed[:, 1]).astype(np.uint64)
    packed, first, inverse, counts = np.unique((low << 32) | high,
        return_index=True, return_inverse=True, return_counts=True)
    edges = np.column_stack((packed >> 32, packed & np.uint64(0xffffffff))).astype(np.int32)
    order = np.argsort(inverse, kind="stable")
    offsets = np.cumsum(counts) - counts
    adjacent = np.repeat(order[offsets] // 3, counts - 1)
    following = np.ones(len(order), dtype=bool)
    following[offsets] = False
    neighbors = order[following] // 3
    graph = coo_matrix((np.ones(len(adjacent)), (adjacent, neighbors)), shape=(len(faces), len(faces)))
    number, labels = connected_components(graph.tocsr(), directed=False)
    global_directed = ids[directed]
    direction = np.where(global_directed[:, 0] < global_directed[:, 1], 1, -1)
    balances = np.bincount(inverse, weights=direction).astype(np.int64)
    return volume, areas, degenerate, (np.sort(ids[edges], axis=1), counts, balances, labels[first // 3], number)
