"""Stitch mesh coordinates and check global topology with bounded SQLite caches."""

from pathlib import Path
from contextlib import closing
import sqlite3

import numpy as np

from core.triangle_geometry import zero_area_triangle_mask
from services.mesh_chunk import MeshChunk
from services.model_service_fields import _raise_if_cancelled, set_generation_stage
from services.work_directory import disk_write_guard
from services.mesh_block_topology import measure_block
from services.bounded_partition_results import bounded_partition_results


TOPOLOGY_BATCH_ROWS = 8_192
TOPOLOGY_CACHE_KIB = 8_192
STITCH_DECIMALS = 12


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

    def __init__(self, directory, dimensions, cancel_check=None, *, bounds_min=None, block_bounds=None,
                 track_components=False):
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
        self.local_counts = np.zeros(4, dtype=np.int64)
        self.track_components = track_components
        self.component_blocks = 0

    def __enter__(self):
        self.connection = sqlite3.connect(self.directory / "topology.sqlite")
        try:
            self.connection.executescript(f"""
                PRAGMA journal_mode=OFF;
                PRAGMA synchronous=OFF;
                PRAGMA temp_store=FILE;
                PRAGMA mmap_size=0;
                PRAGMA cache_size=-{TOPOLOGY_CACHE_KIB};
                CREATE TABLE vertices (key BLOB PRIMARY KEY, id INTEGER, x REAL, y REAL, z REAL) WITHOUT ROWID;
                CREATE TABLE edges (a INTEGER, b INTEGER, count INTEGER, balance INTEGER, component INTEGER,
                                    PRIMARY KEY(a,b)) WITHOUT ROWID;
                CREATE TABLE parents (id INTEGER PRIMARY KEY, parent INTEGER, size INTEGER);
                CREATE TABLE incoming_vertices (key BLOB, local INTEGER, id INTEGER, x REAL, y REAL, z REAL);
                CREATE TABLE incoming_edges (a INTEGER, b INTEGER, count INTEGER, balance INTEGER, component INTEGER);
                CREATE TABLE component_volumes (id INTEGER PRIMARY KEY, volume REAL);
            """)
        except BaseException:
            self.connection.close()
            raise
        return self

    def __exit__(self, *_):
        self.connection.close()

    def append(self, chunk):
        """Return a locally indexed block with globally canonical coordinates."""
        data = self._prepare(chunk)
        return self._accept(data, measure_block(data, self.cancel_check, TOPOLOGY_BATCH_ROWS))

    def _prepare(self, chunk):
        _raise_if_cancelled(self.cancel_check)
        set_generation_stage(f"mesh validation block {self.blocks + 1}")
        self.blocks += 1
        return self._canonicalize(chunk)

    def validated_chunks(self, chunks, workers):
        """Overlap pure validation with upstream meshing and ordered seam merges.

        SQLite and first-coordinate welding stay on the owning thread. Only
        bounded local topology/statistics run in workers; reductions retain the
        original order, including the individual floating-point area sums.
        """
        prepared = (self._prepare(chunk) for chunk in chunks)
        def measure(data):
            return measure_block(data, self.cancel_check, TOPOLOGY_BATCH_ROWS)
        with closing(bounded_partition_results(prepared, measure, workers,
                self.cancel_check, native_runtime=False)) as results:
            for data, measurement in results:
                yield self._accept(data, measurement)

    def _accept(self, data, measurement):
        vertices, faces, ids, shared = data
        volume, areas, degenerate, topology = measurement
        self.triangle_count += len(faces)
        if not len(faces):
            return MeshChunk(vertices, faces)
        self.bounds_valid &= bool(np.all(vertices >= self.bounds_min - 1e-5)
                                  and np.all(vertices <= self.dimensions + 1e-5))
        self.volume += volume
        for area in areas:
            self.area += area
        self.degenerate += degenerate
        edges, counts, balances, components, number = topology
        base = self.component_id
        if self.track_components:
            self._store_face_components(vertices, faces, ids, edges, components, base, number)
        for start in range(0, number, TOPOLOGY_BATCH_ROWS):
            _raise_if_cancelled(self.cancel_check)
            rows = [(base + i, base + i, 1) for i in range(start, min(number, start + TOPOLOGY_BATCH_ROWS))]
            with disk_write_guard(self.directory, len(rows) * 64):
                self.connection.executemany("INSERT INTO parents VALUES (?,?,?)", rows)
        self.component_id += number
        self.components += number
        components = components + base
        if self.block_bounds is not None:
            # An edge with a vertex outside every other block's bounding box
            # cannot recur. Reduce it exactly here instead of inserting it in SQL.
            shared_ids = ids[shared]
            keep = np.isin(edges, shared_ids).all(axis=1)
            c, b = counts[~keep], balances[~keep]
            self.local_counts += (len(c), np.count_nonzero(c == 1),
                                  np.count_nonzero(c > 2), np.count_nonzero((c == 2) & (b != 0)))
            edges, counts, balances, components = (a[keep] for a in (edges, counts, balances, components))
        for start in range(0, len(edges), TOPOLOGY_BATCH_ROWS):
            _raise_if_cancelled(self.cancel_check)
            stop = min(start + TOPOLOGY_BATCH_ROWS, len(edges))
            # Convert a whole SQL batch in NumPy instead of boxing five NumPy
            # scalars per edge through a Python loop on the owning thread.
            rows = np.column_stack((edges[start:stop], counts[start:stop],
                                    balances[start:stop], components[start:stop])).tolist()
            self._merge_edges(rows)
        self.connection.commit()
        return MeshChunk(vertices, faces)

    def _store_face_components(self, vertices, faces, ids, edges, components, base, number):
        """Persist per-face labels so a global component can be selected in bounded RAM."""
        pair_dtype = np.dtype([("a", np.int64), ("b", np.int64)])
        keys = np.ascontiguousarray(edges).view(pair_dtype).ravel()
        order = np.argsort(keys)
        face_edges = np.ascontiguousarray(np.sort(ids[faces[:, :2]], axis=1))
        positions = np.searchsorted(keys[order], face_edges.view(pair_dtype).ravel())
        labels = components[order[positions]]
        volumes = np.zeros(number, dtype=np.float64)
        for start in range(0, len(faces), TOPOLOGY_BATCH_ROWS):
            _raise_if_cancelled(self.cancel_check)
            stop = start + TOPOLOGY_BATCH_ROWS
            triangles = vertices[faces[start:stop]]
            cross_x = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])[:, 0]
            values = cross_x * triangles[:, :, 0].sum(axis=1) / 6.
            volumes += np.bincount(labels[start:stop], weights=values, minlength=number)
        with disk_write_guard(self.directory, labels.nbytes + number * 64):
            np.save(self.directory / f"face-components-{self.component_blocks}.npy", labels + base)
            self.connection.executemany("INSERT INTO component_volumes VALUES (?,?)",
                                        ((base + i, float(v)) for i, v in enumerate(volumes)))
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
        vertices = np.asarray(chunk.vertices, dtype=np.float64)
        faces = np.asarray(chunk.faces, dtype=np.int32)
        if not np.isfinite(vertices).all() or np.any(faces < 0) or np.any(faces >= len(vertices)):
            raise ValueError("Invalid mesh block coordinates or triangle indices.")
        quantized = np.ascontiguousarray(np.round(vertices, STITCH_DECIMALS) + 0.)
        keys = quantized.view(np.dtype((np.void, 24))).ravel()
        keys, first, inverse = np.unique(keys, return_index=True, return_inverse=True)
        canonical = vertices[first].copy()
        ids = np.arange(self.vertex_id, self.vertex_id + len(keys), dtype=np.int64)
        self.vertex_id += len(keys)
        shared = np.ones(len(keys), dtype=bool)
        if self.block_bounds is not None:
            shared[:] = False
            if len(canonical):
                candidates = np.all((self.block_bounds[:, 1] >= canonical.min(axis=0) - 1e-12)
                                    & (self.block_bounds[:, 0] <= canonical.max(axis=0) + 1e-12), axis=1)
                candidates[self.blocks - 1] = False
                for lower, upper in self.block_bounds[candidates]:
                    shared |= np.all((canonical >= lower - 1e-12) & (canonical <= upper + 1e-12), axis=1)
        selected = np.flatnonzero(shared)
        for start in range(0, len(selected), TOPOLOGY_BATCH_ROWS):
            _raise_if_cancelled(self.cancel_check)
            indices = selected[start:start + TOPOLOGY_BATCH_ROWS]
            rows = [(key, local, vertex_id, *point) for key, local, vertex_id, point in zip(
                keys[indices].tolist(), indices.tolist(), ids[indices].tolist(), canonical[indices].tolist())]
            with disk_write_guard(self.directory, len(rows) * 256):
                self.connection.execute("DELETE FROM incoming_vertices")
                self.connection.executemany("INSERT INTO incoming_vertices VALUES (?,?,?,?,?,?)", rows)
                self.connection.execute("""INSERT INTO vertices SELECT key,id,x,y,z FROM incoming_vertices
                                           WHERE true ON CONFLICT(key) DO NOTHING""")
            cursor = self.connection.execute("""SELECT i.local,v.id,v.x,v.y,v.z FROM incoming_vertices i
                                                JOIN vertices v ON i.key=v.key""")
            for local, vertex_id, x, y, z in cursor:
                ids[local] = vertex_id
                canonical[local] = x, y, z
        remapped = inverse.reshape(-1)[faces].astype(np.int32)
        # Match full-mesh cleanup after welding, without moving any coordinates.
        remapped = remapped[~zero_area_triangle_mask(canonical, remapped)]
        used, compact = np.unique(remapped, return_inverse=True)
        return canonical[used], compact.reshape(-1, 3).astype(np.int32), ids[used], shared[used]

    def _root(self, component):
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

    def finish(self):
        """Scan global incidences in bounded batches; no global adjacency arrays."""
        total, open_edges, nonmanifold, inconsistent = map(int, self.local_counts)
        cursor = self.connection.execute("SELECT count,balance FROM edges")
        while True:
            _raise_if_cancelled(self.cancel_check)
            rows = cursor.fetchmany(TOPOLOGY_BATCH_ROWS)
            if not rows:
                break
            counts, balances = np.asarray(rows, dtype=np.int64).T
            total += len(rows)
            open_edges += int(np.count_nonzero(counts == 1))
            nonmanifold += int(np.count_nonzero(counts > 2))
            inconsistent += int(np.count_nonzero((counts == 2) & (balances != 0)))
        report = dict(watertight=bool(total and not open_edges and not nonmanifold),
                      winding_consistent=not bool(inconsistent), non_manifold_edges=nonmanifold,
                      open_edges=open_edges, degenerate_triangles=self.degenerate,
                      connected_components=self.components, bounds_valid=bool(self.bounds_valid),
                      positive_volume=self.volume > 0)
        report["valid"] = bool(report["watertight"] and report["winding_consistent"]
                               and report["positive_volume"] and report["bounds_valid"]
                               and not self.degenerate)
        return report
