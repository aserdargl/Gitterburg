"""Pure block topology and ordered geometry reductions for validation workers."""

from threading import Lock

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from core.rust_backend import RustGridBackend
from core.triangle_geometry import triangle_cross_products
from services.model_service_fields import _raise_if_cancelled

_RUST_MESH = RustGridBackend()


class BlockTopologyCache:
    """Remember the connectivity of the most recently measured periodic block."""

    def __init__(self, *, native=False):
        self._entry = None
        self._lock = Lock()
        self._native = native
        self.hits = 0

    def topology(self, faces):
        key = faces.tobytes()
        with self._lock:
            entry = self._entry
            if entry is not None and entry[0] == key:
                self.hits += 1
                return entry[1]
        topology = _local_topology(faces, native=self._native)
        size = len(key) + sum(array.nbytes for array in topology[:-1])
        if size <= 32 * 1024**2:
            with self._lock:
                self._entry = (key, topology)
        return topology


def measure_block(data, cancel_check, batch_rows, *, topology_cache=None, raw_faces=None, route_seams=None,
                  native=False):
    from services.tpms_morph_mesh import _signed_mesh_volume

    vertices, faces, ids, shared = data
    _raise_if_cancelled(cancel_check)
    areas, degenerate = [], 0
    for start in range(0, len(faces), batch_rows):
        _raise_if_cancelled(cancel_check)
        batch = faces[start:start + batch_rows]
        metrics = _RUST_MESH.triangle_batch_metrics(vertices, batch)
        if metrics is None:
            cross = triangle_cross_products(vertices[batch])
            area = float((.5 * np.linalg.norm(cross, axis=1)).sum())
            # A fixed area cutoff rejects small but valid contour faces.
            zero_area = int(np.count_nonzero(np.all(cross == 0., axis=1)))
        else:
            area, zero_area = metrics
        areas.append(area)
        degenerate += zero_area
    volume = _signed_mesh_volume(vertices, faces)
    if not len(faces):
        return volume, areas, degenerate, None
    if topology_cache is not None and len(raw_faces) == len(faces) and int(raw_faces.max()) + 1 == len(vertices):
        # A weld or removed face can change the connectivity. Confirm that the
        # original index for each corner maps bijectively onto the welded mesh.
        mapping = np.full(len(vertices), -1, dtype=np.int32)
        mapping[raw_faces.ravel()] = faces.ravel()
        if np.all(mapping >= 0) and np.array_equal(mapping[raw_faces], faces):
            edges, counts, balances, labels, number = topology_cache.topology(raw_faces)
            mapped = mapping[edges]
            directions = np.where(mapped[:, 0] < mapped[:, 1], 1, -1)
            edges = np.sort(mapped, axis=1)
            order = np.argsort((edges[:, 0].astype(np.uint64) << 32) | edges[:, 1].astype(np.uint64))
            edges, counts, balances, labels = edges[order], counts[order], (balances * directions)[order], labels[order]
        else:
            edges, counts, balances, labels, number = _local_topology(faces, native=native)
    else:
        edges, counts, balances, labels, number = _local_topology(faces, native=native)
    _raise_if_cancelled(cancel_check)
    global_edges = ids[edges]
    balances = balances * np.where(global_edges[:, 0] < global_edges[:, 1], 1, -1)
    seam_edges = shared[edges[:, 0]] & shared[edges[:, 1]]
    routing = route_seams(vertices, edges, global_edges, seam_edges) if route_seams is not None else None
    return volume, areas, degenerate, (np.sort(global_edges, axis=1), counts, balances, labels, number,
                                       seam_edges, routing)


def _local_topology(faces, *, native=False):
    if native:
        result = _RUST_MESH.mesh_block_face_topology(np.ascontiguousarray(faces))
        if result is not None:
            return result
    directed = faces[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
    low = np.minimum(directed[:, 0], directed[:, 1]).astype(np.uint64)
    high = np.maximum(directed[:, 0], directed[:, 1]).astype(np.uint64)
    packed = (low << 32) | high
    order = np.argsort(packed, kind="stable")
    ordered = packed[order]
    first_in_group = np.empty(len(order), dtype=bool)
    first_in_group[0] = True
    first_in_group[1:] = ordered[1:] != ordered[:-1]
    offsets = np.flatnonzero(first_in_group)
    counts = np.diff(offsets, append=len(order))
    first_faces = order[offsets] // 3
    unique_edges = ordered[offsets]
    edges = np.column_stack((unique_edges >> 32, unique_edges & np.uint64(0xffffffff))).astype(np.int32)
    adjacent = np.repeat(first_faces, counts - 1)
    neighbors = order[~first_in_group] // 3
    graph = coo_matrix((np.ones(len(adjacent)), (adjacent, neighbors)), shape=(len(faces), len(faces)))
    number, labels = connected_components(graph.tocsr(), directed=False)
    direction = np.where(directed[:, 0] < directed[:, 1], 1, -1)
    balances = np.add.reduceat(direction[order], offsets)
    return edges, counts, balances, labels[first_faces], number
