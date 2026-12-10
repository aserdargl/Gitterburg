"""Stitch mesh coordinates and check global topology with bounded SQLite caches."""

from pathlib import Path
from contextlib import closing
from functools import partial
import sqlite3

import numpy as np

from core.rust_backend import RustGridBackend
from core.triangle_geometry import zero_area_triangle_mask
from services.mesh_chunk import MeshChunk
from services.model_service_fields import _raise_if_cancelled, set_generation_stage
from services.work_directory import disk_write_guard
from services.mesh_block_topology import measure_block
from services.seam_edge_index import ComponentForest, SeamEdgeIndex
from services.seam_vertex_index import SeamVertexIndex
from services.bounded_partition_results import bounded_partition_results


TOPOLOGY_BATCH_ROWS = 8_192
TOPOLOGY_CACHE_KIB = 8_192
_MAX_SPATIAL_TOPOLOGY_CACHE_KIB = 65_536
STITCH_DECIMALS = 12
_VERTEX_BATCH_ROWS = 1_024
_VERTEX_LOOKUP_ROWS = 8_192
_VERTEX_COLUMNS = 5
_EDGE_BATCH_ROWS = 1_024
_EDGE_COLUMNS = 5
_EDGE_UPSERT = """ON CONFLICT(a,b) DO UPDATE SET count=edges.count+excluded.count,
                  balance=edges.balance+excluded.balance, component=excluded.component"""
_VERTEX_RECORD_DTYPE = np.dtype([
    ("key", "V24"), ("id", np.int64), ("x", np.float64), ("y", np.float64), ("z", np.float64),
])
_RUST_MESH = RustGridBackend()


def mesh_block_bounds(chunks, offset=0.):
    """Small metadata only; keep every block's borrowed arrays on disk."""
    boxes = []
    for chunk in chunks:
        if len(chunk.vertices):
            boxes.append((chunk.vertices.min(axis=0) + offset, chunk.vertices.max(axis=0) + offset))
        else:
            boxes.append((np.full(3, np.inf), np.full(3, -np.inf)))
    return boxes


class DiskMeshValidator:
    """Consume one block at a time; retain global vertices, edges and unions on disk.

    Only local arrays and fixed-size SQL batches live in RAM. Shared vertices
    keep the first original coordinate, matching the existing precise weld.
    Local face components are joined through shared edges using a disk forest.
    """

    def __init__(self, directory, dimensions=None, cancel_check=None, *, bounds_min=None, block_bounds=None,
                 track_components=False, index_only=False, exact_block_bounds=False, native_blocks=False):
        self.directory = Path(directory)
        self.dimensions = np.asarray(dimensions)
        self.bounds_min = np.zeros(3) if bounds_min is None else np.asarray(bounds_min)
        self.cancel_check = cancel_check
        self.vertex_id = self.component_id = self.components = 0
        self.triangle_count = self.degenerate = self.blocks = 0
        self.volume = self.area = 0.
        self.bounds_valid = True
        self.connection = None
        self.block_bounds = None if block_bounds is None else np.asarray(block_bounds, dtype=np.float64)
        self.key_bounds = None
        if exact_block_bounds and self.block_bounds is not None and not index_only:
            populated = np.all(self.block_bounds[:, 0] <= self.block_bounds[:, 1], axis=1)
            with np.errstate(over="ignore", invalid="ignore"):
                key_bounds = np.round(self.block_bounds, STITCH_DECIMALS)
            if np.isfinite(key_bounds[populated]).all():
                self.key_bounds = key_bounds
        self.local_counts = np.zeros(4, dtype=np.int64)
        self.track_components = track_components
        self.index_only = index_only
        self.native_blocks = native_blocks and not index_only
        self.component_blocks = 0
        self._vertex_upsert = {}
        self._vertex_lookup = {}
        self._edge_upsert = {}
        self._direct_edges = self.key_bounds is not None
        self._seam_index = self._seam_edges = self._forest = None
        self._accepted_blocks = 0
        if self.key_bounds is not None:
            from services.performance_runtime import current_performance_settings

            # Same 1/64 cache allowance the SQLite seam pages used; beyond it the
            # live seam records spill to their SQLite tables.
            budget = current_performance_settings().cache_byte_limit // 64
            self._seam_index = SeamVertexIndex(self.key_bounds, budget)
            if self._direct_edges:
                self._seam_edges = SeamEdgeIndex(self.key_bounds, budget)
                self._forest = ComponentForest()

    def __enter__(self):
        self.connection = sqlite3.connect(self.directory / "topology.sqlite")
        try:
            cache_kib = TOPOLOGY_CACHE_KIB
            if self.key_bounds is not None:
                from services.performance_runtime import current_performance_settings

                # Use at most 1/64 of the configured cache allowance for the
                # active seam pages, with a fixed hard limit.
                allowance = current_performance_settings().cache_byte_limit // (64 * 1024)
                cache_kib = max(cache_kib, min(allowance, _MAX_SPATIAL_TOPOLOGY_CACHE_KIB))
            self.connection.executescript(f"""
                PRAGMA journal_mode=OFF;
                PRAGMA synchronous=OFF;
                PRAGMA temp_store=FILE;
                PRAGMA mmap_size=0;
                PRAGMA cache_size=-{cache_kib};
                ATTACH DATABASE ':memory:' AS staging;
                CREATE TABLE staging.incoming_vertices (key BLOB, local INTEGER, id INTEGER, x REAL, y REAL, z REAL);
            """)
            if self.index_only:
                # SQLite assigns consecutive row IDs in first-seen key order.
                self.connection.execute(
                    "CREATE TABLE vertices (id INTEGER PRIMARY KEY, key BLOB UNIQUE, x REAL, y REAL, z REAL)"
                )
                return self
            self.connection.executescript("""
                CREATE TABLE vertices (key BLOB PRIMARY KEY, id INTEGER, x REAL, y REAL, z REAL) WITHOUT ROWID;
                CREATE TABLE edges (a INTEGER, b INTEGER, count INTEGER, balance INTEGER, component INTEGER,
                                    PRIMARY KEY(a,b)) WITHOUT ROWID;
                CREATE TABLE parents (id INTEGER PRIMARY KEY, parent INTEGER, size INTEGER);
                CREATE TABLE component_volumes (id INTEGER PRIMARY KEY, volume REAL);
            """)
            if self._direct_edges:
                self.connection.executescript("""
                    CREATE TABLE staging.edge_pairs (previous INTEGER, current INTEGER,
                                                    PRIMARY KEY(previous,current)) WITHOUT ROWID;
                    CREATE TEMP TRIGGER merge_edge_components AFTER UPDATE OF component ON main.edges
                    WHEN old.component <> new.component BEGIN
                        INSERT INTO edge_pairs VALUES (old.component,new.component) ON CONFLICT DO NOTHING;
                    END;
                """)
            else:
                self.connection.execute(
                    "CREATE TABLE staging.incoming_edges "
                    "(a INTEGER, b INTEGER, count INTEGER, balance INTEGER, component INTEGER)"
                )
        except BaseException:
            self.connection.close()
            raise
        return self

    def __exit__(self, *_):
        self.connection.close()

    def append(self, chunk):
        """Return a locally indexed block with globally canonical coordinates."""
        item = self._prepare_measurement(chunk)
        return self._accept(item[0], self._measure(item))

    def index_faces(self, chunk):
        """Weld and clean a block, returning zero-based export indices."""
        if not self.index_only:
            raise ValueError("Export indexing was not enabled.")
        _, faces, ids, _ = self._canonicalize(chunk)
        return ids[faces] - 1

    def _begin_block(self, report_progress):
        _raise_if_cancelled(self.cancel_check)
        if report_progress:
            set_generation_stage(f"mesh validation block {self.blocks + 1}")
        self.blocks += 1

    def _prepare(self, chunk, *, report_progress=True):
        self._begin_block(report_progress)
        return self._canonicalize(chunk)

    def validated_chunks(self, chunks, workers, *, report_progress=True, topology_cache=None):
        """Overlap pure validation with upstream meshing and ordered seam merges.

        SQLite and first-coordinate welding stay on the owning thread. Block-local
        quantization and seam selection run in workers before it, and bounded
        local topology/statistics after it; reductions retain the original
        order, including the individual floating-point area sums.
        """
        first_block = self.blocks
        # Only the native grouping releases the GIL; NumPy's void-key unique
        # would contend with the owning thread instead of running in parallel.
        local_workers = workers if self.native_blocks else 1

        def local_canonical(item):
            index, chunk = item
            return self._local_canonical(chunk, first_block + index)

        def compact_and_measure(item):
            welded, raw_faces, routing = item
            data = self._compact_welded(welded)
            measurement = self._measure((data, raw_faces, routing), topology_cache=topology_cache)
            if self.track_components:
                measurement = (*measurement, self._face_components(data, measurement))
            return data, measurement

        with closing(bounded_partition_results(enumerate(chunks), local_canonical, local_workers,
                self.cancel_check, native_runtime=False)) as local_results:
            prepared = (self._prepare_measurement(chunk, report_progress=report_progress,
                                                  keep_faces=topology_cache is not None, local=local)
                        for (_, chunk), local in local_results)
            with closing(bounded_partition_results(prepared, compact_and_measure,
                    workers, self.cancel_check, native_runtime=False)) as results:
                for _item, (data, measurement) in results:
                    yield self._accept(data, measurement)

    def _prepare_measurement(self, chunk, *, report_progress=True, keep_faces=False, local=None):
        routing = None
        if self.key_bounds is not None:
            routing = partial(self._route_spatial_edges, self.blocks, self.vertex_id)
        data = (self._prepare(chunk, report_progress=report_progress) if local is None
                else self._prepare_welded(local, report_progress=report_progress))
        return data, np.asarray(chunk.faces, dtype=np.int32) if keep_faces else None, routing

    def _prepare_welded(self, local, *, report_progress=True):
        self._begin_block(report_progress)
        return self._weld_local(local, compact=False)

    def _measure(self, item, *, topology_cache=None):
        data, raw_faces, routing = item
        if not self.native_blocks and topology_cache is None and routing is None:
            return measure_block(data, self.cancel_check, TOPOLOGY_BATCH_ROWS)
        return measure_block(data, self.cancel_check, TOPOLOGY_BATCH_ROWS, topology_cache=topology_cache,
                             raw_faces=raw_faces, route_seams=routing, native=self.native_blocks)

    def _accept(self, data, measurement):
        vertices, faces, ids, _ = data
        volume, areas, degenerate, topology, *face_components = measurement
        block = self._accepted_blocks
        self._accepted_blocks += 1
        self.triangle_count += len(faces)
        if not len(faces):
            return MeshChunk(vertices, faces)
        self.bounds_valid &= bool(np.all(vertices >= self.bounds_min - 1e-5)
                                  and np.all(vertices <= self.dimensions + 1e-5))
        self.volume += volume
        for area in areas:
            self.area += area
        self.degenerate += degenerate
        edges, counts, balances, components, number, seam_edges, routing = topology
        base = self.component_id
        if self.track_components:
            labels, volumes = (face_components[0] if face_components and face_components[0] is not None
                               else self._face_components(data, measurement))
            self._store_face_components(labels, volumes, base)
        if self._forest is not None:
            self._forest.extend(number)
        for start in range(0, number if self._forest is None else 0, TOPOLOGY_BATCH_ROWS):
            _raise_if_cancelled(self.cancel_check)
            rows = [(base + i, base + i, 1) for i in range(start, min(number, start + TOPOLOGY_BATCH_ROWS))]
            with disk_write_guard(self.directory, len(rows) * 64):
                self.connection.executemany("INSERT INTO parents VALUES (?,?,?)", rows)
        self.component_id += number
        self.components += number
        components = components + base
        if routing is not None and self._seam_edges is not None:
            previous, new = routing
            self._count_local_edges(counts, balances, ~(previous | new))
            self._accept_seam_edges(block, edges, counts, balances, components, previous, new)
            return MeshChunk(vertices, faces)
        if routing is not None:
            previous, new = routing
            self._count_local_edges(counts, balances, ~(previous | new))
            self._save_edge_batches(edges[new], counts[new], balances[new], components[new], self._insert_edges)
            edges, counts, balances, components = (array[previous] for array in (edges, counts, balances, components))
        elif self.block_bounds is not None:
            # An edge with a vertex outside every other block's bounding box
            # cannot recur. Reduce it exactly here instead of inserting it in SQL.
            self._count_local_edges(counts, balances, ~seam_edges)
            edges, counts, balances, components = (a[seam_edges] for a in (edges, counts, balances, components))
        self._save_edge_batches(edges, counts, balances, components, self._merge_edges)
        if self.key_bounds is None:
            self.connection.commit()
        return MeshChunk(vertices, faces)

    def _accept_seam_edges(self, block, edges, counts, balances, components, previous, new):
        index = self._seam_edges
        index.release_before(block)
        arrays = (edges, counts, balances, components)
        earlier = tuple(array[previous] for array in arrays)
        matched, pairs = index.upsert(block, *earlier)
        for start in range(0, len(pairs), TOPOLOGY_BATCH_ROWS):
            _raise_if_cancelled(self.cancel_check)
            for first, second in pairs[start:start + TOPOLOGY_BATCH_ROWS].tolist():
                self._union(first, second)
        unmatched = tuple(array[~matched] for array in earlier)
        later = tuple(array[new] for array in arrays)
        if index.spilled:
            # Unmatched incidences may still be in the spilled SQLite rows.
            self._save_edge_batches(*unmatched, self._upsert_edges)
            index.add(block, *later)
        else:
            index.add(block, *(np.concatenate(pair) for pair in zip(later, unmatched)))
        if index.over_budget():
            for segment in index.drain():
                self._save_edge_batches(*segment, self._insert_edges)

    def _count_local_edges(self, counts, balances, local):
        c, b = counts[local], balances[local]
        self.local_counts += (len(c), np.count_nonzero(c == 1),
                              np.count_nonzero(c > 2), np.count_nonzero((c == 2) & (b != 0)))

    def _save_edge_batches(self, edges, counts, balances, components, write):
        for start in range(0, len(edges), TOPOLOGY_BATCH_ROWS):
            _raise_if_cancelled(self.cancel_check)
            stop = min(start + TOPOLOGY_BATCH_ROWS, len(edges))
            # Convert a whole SQL batch in NumPy instead of boxing five NumPy
            # scalars per edge through a Python loop on the owning thread.
            rows = np.column_stack((edges[start:stop], counts[start:stop],
                                    balances[start:stop], components[start:stop])).tolist()
            write(rows)

    def _route_spatial_edges(self, block, first_vertex_id, vertices, local_edges, global_edges, seam_edges):
        # An edge can recur only if both rounded endpoint keys fit in the same
        # other block. A freshly assigned vertex ID also excludes an old edge.
        previous = np.zeros(len(seam_edges), dtype=bool)
        new = np.zeros_like(previous)
        candidates = np.flatnonzero(seam_edges)
        if not len(candidates):
            return previous, new
        rounded = np.round(vertices, STITCH_DECIMALS)
        neighbors = np.all((self.key_bounds[:, 1] >= rounded.min(axis=0))
                           & (self.key_bounds[:, 0] <= rounded.max(axis=0)), axis=1)
        neighbors[block] = False
        candidate_edges = local_edges[candidates]
        can_match_previous = np.all(global_edges[candidates] < first_vertex_id, axis=1)
        if self.native_blocks:
            routing = _RUST_MESH.mesh_block_seam_edge_routes(
                rounded, candidate_edges, can_match_previous,
                self.key_bounds[:block][neighbors[:block]],
                self.key_bounds[block + 1:][neighbors[block + 1:]],
            )
            _raise_if_cancelled(self.cancel_check)
            if routing is not None:
                previous[candidates], new[candidates] = routing
                return previous, new
        left, right = candidate_edges.T
        x, y, z = rounded.T.copy()
        past = np.zeros(len(candidates), dtype=bool)
        future = np.zeros_like(past)
        for index in np.flatnonzero(neighbors):
            _raise_if_cancelled(self.cancel_check)
            lower, upper = self.key_bounds[index]
            inside = _within_box(x, y, z, lower, upper)
            same_box = inside[left] & inside[right]
            if index < block:
                past |= same_box
            else:
                future |= same_box
        past &= can_match_previous
        previous[candidates] = past
        new[candidates] = future & ~past
        return previous, new

    def _face_components(self, data, measurement):
        """Label each face with its local component and sum component volumes.

        Pure per-block work: ordered pipelines run it in block workers so the
        owning thread only stores the result.
        """
        vertices, faces, ids, _ = data
        topology = measurement[3]
        if topology is None or not len(faces):
            return None
        edges, components, number = topology[0], topology[3], topology[4]
        face_edges = np.sort(ids[faces[:, :2]], axis=1)
        if len(edges) and int(edges.max()) < 2**32:
            # Packed integer keys sort far faster than a two-field structured dtype.
            keys = (edges[:, 0].astype(np.uint64) << np.uint64(32)) | edges[:, 1].astype(np.uint64)
            queries = (face_edges[:, 0].astype(np.uint64) << np.uint64(32)) | face_edges[:, 1].astype(np.uint64)
        else:
            pair_dtype = np.dtype([("a", np.int64), ("b", np.int64)])
            keys = np.ascontiguousarray(edges, dtype=np.int64).view(pair_dtype).ravel()
            queries = np.ascontiguousarray(face_edges, dtype=np.int64).view(pair_dtype).ravel()
        order = np.argsort(keys)
        labels = components[order[np.searchsorted(keys[order], queries)]]
        volumes = np.zeros(number, dtype=np.float64)
        for start in range(0, len(faces), TOPOLOGY_BATCH_ROWS):
            _raise_if_cancelled(self.cancel_check)
            stop = start + TOPOLOGY_BATCH_ROWS
            triangles = vertices[faces[start:stop]]
            cross_x = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])[:, 0]
            values = cross_x * triangles[:, :, 0].sum(axis=1) / 6.
            volumes += np.bincount(labels[start:stop], weights=values, minlength=number)
        return labels, volumes

    def _store_face_components(self, labels, volumes, base):
        """Persist per-face labels so a global component can be selected in bounded RAM."""
        with disk_write_guard(self.directory, labels.nbytes + len(volumes) * 64):
            np.save(self.directory / f"face-components-{self.component_blocks}.npy", labels + base)
            self.connection.executemany("INSERT INTO component_volumes VALUES (?,?)",
                                        ((base + i, float(v)) for i, v in enumerate(volumes.tolist())))
        self.component_blocks += 1

    def largest_component_chunks(self, chunks):
        """Yield only the largest oriented-volume component after global seam unions."""
        if not self.track_components:
            raise ValueError("Component tracking was not enabled.")
        self.connection.execute("CREATE TABLE root_volumes (id INTEGER PRIMARY KEY, volume REAL)")
        cursor = self.connection.execute("SELECT id,volume FROM component_volumes")
        while rows := cursor.fetchmany(TOPOLOGY_BATCH_ROWS):
            _raise_if_cancelled(self.cancel_check)
            for component, volume in rows:
                root, _ = self._root(component)
                self.connection.execute("""INSERT INTO root_volumes VALUES (?,?) ON CONFLICT(id)
                    DO UPDATE SET volume=root_volumes.volume+excluded.volume""", (root, volume))
        selected = self.connection.execute("SELECT id FROM root_volumes ORDER BY volume DESC,id LIMIT 1").fetchone()
        if selected is None:
            return
        block = 0
        for chunk in chunks:
            _raise_if_cancelled(self.cancel_check)
            if not len(chunk.faces):
                yield chunk
                continue
            labels = np.load(self.directory / f"face-components-{block}.npy", allow_pickle=False)
            block += 1
            unique, inverse = np.unique(labels, return_inverse=True)
            roots = np.array([self._root(int(label))[0] for label in unique])
            faces = chunk.faces[roots[inverse] == selected[0]]
            used, compact = np.unique(faces, return_inverse=True)
            yield MeshChunk(chunk.vertices[used], compact.reshape(-1, 3).astype(np.int32))

    def _canonicalize(self, chunk):
        return self._weld_local(self._local_canonical(chunk, self.blocks - 1))

    def _local_canonical(self, chunk, block):
        """Quantize, group and select seam vertices of one block.

        Reads only immutable validator settings, so ordered pipelines run it
        in worker threads ahead of the sequential welding step.
        """
        vertices = np.asarray(chunk.vertices, dtype=np.float64)
        faces = np.asarray(chunk.faces, dtype=np.int32)
        if not np.isfinite(vertices).all() or np.any(faces < 0) or np.any(faces >= len(vertices)):
            raise ValueError("Invalid mesh block coordinates or triangle indices.")
        quantized = np.ascontiguousarray(np.round(vertices, STITCH_DECIMALS) + 0.)
        keys = quantized.view(np.dtype((np.void, 24))).ravel()
        groups = None
        if self.native_blocks:
            groups = _RUST_MESH.group_mesh_block_vertices(quantized.view(np.uint8))
            _raise_if_cancelled(self.cancel_check)
        if groups is None:
            keys, first, inverse = np.unique(keys, return_index=True, return_inverse=True)
        else:
            first, inverse = groups
            keys = keys[first]
        canonical = vertices[first].copy()
        shared = np.ones(len(keys), dtype=bool)
        if self.block_bounds is not None:
            shared[:] = False
            if len(canonical):
                candidates = np.all((self.block_bounds[:, 1] >= canonical.min(axis=0) - 1e-12)
                                    & (self.block_bounds[:, 0] <= canonical.max(axis=0) + 1e-12), axis=1)
                candidates[block] = False
                x, y, z = canonical.T.copy()
                for lower, upper in self.block_bounds[candidates]:
                    shared |= _within_box(x, y, z, lower - 1e-12, upper + 1e-12)
        return faces, keys, inverse, groups is not None, canonical, shared

    def _weld_local(self, local, *, compact=True):
        """Assign global vertex IDs in block order and weld seams against earlier blocks."""
        faces, keys, inverse, grouped, canonical, shared = local
        ids = np.arange(self.vertex_id, self.vertex_id + len(keys), dtype=np.int64)
        self.vertex_id += len(keys)
        selected = np.flatnonzero(shared)
        if self.key_bounds is not None and len(selected):
            self._weld_spatial_vertices(keys, selected, ids, canonical)
        elif not self.index_only and sqlite3.sqlite_version_info >= (3, 35, 0):
            self._weld_vertices(keys, selected, ids, canonical)
        else:
            self._weld_vertices_staged(keys, selected, ids, canonical)
        welded = faces, inverse, grouped, canonical, ids, shared
        return self._compact_welded(welded) if compact else welded

    def _compact_welded(self, welded):
        """Drop welded zero-area triangles and unused vertices; block-local, worker safe."""
        faces, inverse, grouped, canonical, ids, shared = welded
        if grouped:
            compacted = _RUST_MESH.compact_welded_mesh_block(canonical, faces, inverse)
            _raise_if_cancelled(self.cancel_check)
            if compacted is not None:
                used, remapped = compacted
                return canonical[used], remapped, ids[used], shared[used]
        remapped = inverse.reshape(-1)[faces].astype(np.int32)
        # Match full-mesh cleanup after welding, without moving any coordinates.
        remapped = remapped[~zero_area_triangle_mask(canonical, remapped)]
        if self.index_only:
            return canonical, remapped, ids, shared
        used_mask = np.zeros(len(canonical), dtype=bool)
        used_mask[remapped] = True
        used = np.flatnonzero(used_mask)
        compact = np.empty(len(canonical), dtype=np.int32)
        compact[used] = np.arange(len(used), dtype=np.int32)
        return canonical[used], compact[remapped], ids[used], shared[used]

    def _weld_spatial_vertices(self, keys, selected, ids, canonical):
        # Retain the original shared-vertex test for topology. Rounded bounds
        # are only used to prove that an exact key cannot be seen in another
        # block in the indicated direction.
        rounded = keys[selected].view(np.float64).reshape(-1, 3)
        candidates = np.all((self.key_bounds[:, 1] >= rounded.min(axis=0))
                            & (self.key_bounds[:, 0] <= rounded.max(axis=0)), axis=1)
        block = self.blocks - 1
        candidates[block] = False
        x, y, z = rounded.T.copy()
        previous = np.zeros(len(selected), dtype=bool)
        future = np.zeros_like(previous)
        for index in np.flatnonzero(candidates):
            lower, upper = self.key_bounds[index]
            direction = previous if index < block else future
            direction |= _within_box(x, y, z, lower, upper)

        # Match the existing REAL-column readback, including normalized zero,
        # even when a vertex can stay local without a SQLite round trip.
        points = canonical[selected]
        points[points == 0.] = 0.
        canonical[selected] = points
        database_keys = _disk_vertex_keys(rounded[:, ::-1], keys.dtype)
        index = self._seam_index
        index.release_before(block)
        found = np.zeros(len(selected), dtype=bool)
        queried = np.flatnonzero(previous)
        hit, hit_ids, hit_points = index.lookup(database_keys[queried], rounded[queried])
        matched = queried[hit]
        found[matched] = True
        ids[selected[matched]] = hit_ids[hit]
        canonical[selected[matched]] = hit_points[hit]
        if index.spilled:
            found |= self._lookup_spatial_vertices(database_keys, previous & ~found, selected, ids, canonical)
        pending = np.flatnonzero(future & ~found)
        order = np.argsort(database_keys[pending])
        pending = pending[order]
        indices = selected[pending]
        index.add(block, database_keys[pending], ids[indices], canonical[indices])
        if index.over_budget():
            for segment in index.drain():
                self._insert_spatial_vertices(*segment)

    def _insert_spatial_vertices(self, keys, vertex_ids, points):
        for start in range(0, len(keys), TOPOLOGY_BATCH_ROWS):
            _raise_if_cancelled(self.cancel_check)
            stop = start + TOPOLOGY_BATCH_ROWS
            rows = [(key, vertex_id, *point) for key, vertex_id, point in zip(
                keys[start:stop].tolist(), vertex_ids[start:stop].tolist(), points[start:stop].tolist(), strict=True,
            )]
            with disk_write_guard(self.directory, len(rows) * 256):
                self.connection.executemany("INSERT INTO vertices VALUES (?,?,?,?,?)", rows)

    def _lookup_spatial_vertices(self, keys, previous, selected, ids, canonical):
        found = np.zeros(len(selected), dtype=bool)
        pending = np.flatnonzero(previous)
        pending = pending[np.argsort(keys[pending])]
        batch_rows = min(_VERTEX_LOOKUP_ROWS, self.connection.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER))
        for start in range(0, len(pending), batch_rows):
            _raise_if_cancelled(self.cancel_check)
            batch = pending[start:start + batch_rows]
            query = self._vertex_lookup.get(len(batch))
            if query is None:
                placeholders = ",".join("?" for _ in batch)
                query = f"SELECT key,id,x,y,z FROM vertices WHERE key IN ({placeholders})"
                if len(batch) == batch_rows:
                    self._vertex_lookup[len(batch)] = query
            batch_keys = keys[batch]
            cursor = self.connection.execute(query, batch_keys.tolist())
            matches = np.fromiter(cursor, dtype=_VERTEX_RECORD_DTYPE)
            matched = batch[np.searchsorted(batch_keys, matches["key"])]
            found[matched] = True
            destinations = selected[matched]
            ids[destinations] = matches["id"]
            canonical[destinations] = np.column_stack((matches["x"], matches["y"], matches["z"]))
        return found

    def _weld_vertices(self, keys, selected, ids, canonical):
        rounded = keys[selected].view(np.float64).reshape(-1, 3)
        if self.block_bounds is not None:
            rounded = rounded[:, ::-1]
        database_keys = _disk_vertex_keys(rounded, keys.dtype)
        order = np.argsort(database_keys)
        database_keys = database_keys[order]
        selected = selected[order]
        batch_rows = min(_VERTEX_BATCH_ROWS,
                         self.connection.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) // _VERTEX_COLUMNS)
        for start in range(0, len(selected), batch_rows):
            _raise_if_cancelled(self.cancel_check)
            indices = selected[start:start + batch_rows]
            batch_keys = database_keys[start:start + batch_rows]
            size = len(indices)
            statement = self._vertex_upsert.get(size)
            if statement is None:
                placeholders = ",".join(["(?,?,?,?,?)"] * size)
                # RETURNING gives the original record for a conflict. Do not
                # replace its coordinates or its first-assigned ID.
                statement = f"""INSERT INTO vertices VALUES {placeholders}
                    ON CONFLICT(key) DO UPDATE SET id=vertices.id RETURNING key,id,x,y,z"""
                if size == batch_rows:
                    self._vertex_upsert[size] = statement
            arguments = [value for key, vertex_id, point in zip(
                batch_keys.tolist(), ids[indices].tolist(), canonical[indices].tolist(), strict=True,
            ) for value in (key, vertex_id, *point)]
            with disk_write_guard(self.directory, size * 256):
                cursor = self.connection.execute(statement, arguments)
                matches = np.fromiter(cursor, dtype=_VERTEX_RECORD_DTYPE, count=size)
            # SQLite does not promise RETURNING row order.
            destinations = indices[np.searchsorted(batch_keys, matches["key"])]
            ids[destinations] = matches["id"]
            canonical[destinations] = np.column_stack((matches["x"], matches["y"], matches["z"]))

    def _weld_vertices_staged(self, keys, selected, ids, canonical):
        for start in range(0, len(selected), TOPOLOGY_BATCH_ROWS):
            _raise_if_cancelled(self.cancel_check)
            indices = selected[start:start + TOPOLOGY_BATCH_ROWS]
            rows = [(key, local, vertex_id, *point) for key, local, vertex_id, point in zip(
                keys[indices].tolist(), indices.tolist(), ids[indices].tolist(), canonical[indices].tolist())]
            with disk_write_guard(self.directory, len(rows) * 256):
                self.connection.execute("DELETE FROM incoming_vertices")
                self.connection.executemany("INSERT INTO incoming_vertices VALUES (?,?,?,?,?,?)", rows)
                if self.index_only:
                    self.connection.execute("""INSERT INTO vertices(key,x,y,z)
                        SELECT key,x,y,z FROM incoming_vertices WHERE true ORDER BY rowid
                        ON CONFLICT(key) DO NOTHING""")
                else:
                    self.connection.execute("""INSERT INTO vertices SELECT key,id,x,y,z FROM incoming_vertices
                                               WHERE true ON CONFLICT(key) DO NOTHING""")
            cursor = self.connection.execute("""SELECT i.local,v.id,v.x,v.y,v.z FROM incoming_vertices i
                                                JOIN vertices v ON i.key=v.key""")
            for local, vertex_id, x, y, z in cursor:
                ids[local] = vertex_id
                canonical[local] = x, y, z

    def _root(self, component):
        if self._forest is not None:
            root = self._forest.root(component)
            return root, int(self._forest.size[root])
        path = []
        while True:
            parent, size = self.connection.execute("SELECT parent,size FROM parents WHERE id=?", (component,)).fetchone()
            if parent == component:
                break
            path.append(component)
            component = parent
        for child in path:
            self.connection.execute("UPDATE parents SET parent=? WHERE id=?", (component, child))
        return component, size

    def _union(self, first, second):
        if self._forest is not None:
            if self._forest.union(first, second):
                self.components -= 1
            return
        a, size_a = self._root(first)
        b, size_b = self._root(second)
        if a == b:
            return
        if size_a < size_b:
            a, b, size_a, size_b = b, a, size_b, size_a
        self.connection.execute("UPDATE parents SET parent=? WHERE id=?", (a, b))
        self.connection.execute("UPDATE parents SET size=? WHERE id=?", (size_a + size_b, a))
        self.components -= 1

    def _merge_edges(self, rows):
        if self._direct_edges:
            self._upsert_edges(rows)
            return
        with disk_write_guard(self.directory, len(rows) * 256):
            self.connection.execute("DELETE FROM incoming_edges")
            self.connection.executemany("INSERT INTO incoming_edges VALUES (?,?,?,?,?)", rows)
            pairs = self.connection.execute("""SELECT DISTINCT e.component,i.component FROM incoming_edges i
                                               JOIN edges e ON i.a=e.a AND i.b=e.b""")
            for first, second in pairs:
                _raise_if_cancelled(self.cancel_check)
                self._union(first, second)
            self.connection.execute("""INSERT INTO edges SELECT * FROM incoming_edges WHERE true
                ON CONFLICT(a,b) DO UPDATE SET count=edges.count+excluded.count,
                                              balance=edges.balance+excluded.balance""")

    def _insert_edges(self, rows):
        with disk_write_guard(self.directory, len(rows) * 256):
            self.connection.executemany("INSERT INTO edges VALUES (?,?,?,?,?)", rows)

    def _upsert_edges(self, rows):
        """Accumulate edge incidences and collect component pairs in one index pass."""
        batch_rows = min(_EDGE_BATCH_ROWS,
                         self.connection.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) // _EDGE_COLUMNS)
        with disk_write_guard(self.directory, len(rows) * 256):
            for start in range(0, len(rows), batch_rows):
                _raise_if_cancelled(self.cancel_check)
                batch = rows[start:start + batch_rows]
                statement = self._edge_upsert.get(len(batch))
                if statement is None:
                    placeholders = ",".join(["(?,?,?,?,?)"] * len(batch))
                    statement = f"INSERT INTO edges VALUES {placeholders} {_EDGE_UPSERT}"
                    if len(batch) == batch_rows:
                        self._edge_upsert[batch_rows] = statement
                self.connection.execute(statement, [value for row in batch for value in row])
            # Each collision joins the old and new components. Keeping the most
            # recent component on the edge preserves transitive connectivity.
            for first, second in self.connection.execute("SELECT previous,current FROM edge_pairs"):
                _raise_if_cancelled(self.cancel_check)
                self._union(first, second)
            self.connection.execute("DELETE FROM edge_pairs")

    def finish(self):
        """Scan global incidences in bounded batches; no global adjacency arrays."""
        if self.key_bounds is not None:
            # This scratch database can share a transaction across all blocks
            # while SQLite's bounded cache spills to disk.
            _raise_if_cancelled(self.cancel_check)
            self.connection.commit()
        local_counts = self.local_counts
        if self._seam_edges is not None:
            local_counts = local_counts + self._seam_edges.counts()
        total, open_edges, nonmanifold, inconsistent = (
            int(local) + on_disk for local, on_disk in zip(local_counts, self._count_disk_edges(), strict=True)
        )
        report = dict(watertight=bool(total and not open_edges and not nonmanifold),
                      winding_consistent=not bool(inconsistent), non_manifold_edges=nonmanifold,
                      open_edges=open_edges, degenerate_triangles=self.degenerate,
                      connected_components=self.components, bounds_valid=bool(self.bounds_valid),
                      positive_volume=self.volume > 0)
        report["valid"] = bool(report["watertight"] and report["winding_consistent"]
                               and report["positive_volume"] and report["bounds_valid"]
                               and not self.degenerate)
        return report

    def _count_disk_edges(self):
        _raise_if_cancelled(self.cancel_check)
        cancelled = False

        def should_stop():
            nonlocal cancelled
            cancelled = bool(self.cancel_check and self.cancel_check())
            return int(cancelled)

        if self.cancel_check is not None:
            self.connection.set_progress_handler(should_stop, TOPOLOGY_BATCH_ROWS)
        try:
            return self.connection.execute("""SELECT count(*), coalesce(sum(count = 1), 0),
                coalesce(sum(count > 2), 0), coalesce(sum(count = 2 AND balance != 0), 0) FROM edges""").fetchone()
        except sqlite3.OperationalError:
            _raise_if_cancelled(lambda: cancelled)
            raise
        finally:
            if self.cancel_check is not None:
                self.connection.set_progress_handler(None, 0)


def _disk_vertex_keys(coordinates, dtype):
    # Big-endian keys preserve exact equality. Z/Y/X order for partitioned
    # meshes keeps nearby keys together as validation walks the Z bands.
    return coordinates.astype(">f8", order="C").view(dtype).ravel()


def _within_box(x, y, z, lower, upper):
    return ((x >= lower[0]) & (x <= upper[0]) & (y >= lower[1]) & (y <= upper[1])
            & (z >= lower[2]) & (z <= upper[2]))
