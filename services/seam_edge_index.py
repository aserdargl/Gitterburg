"""In-memory seam edge incidences for partitioned mesh validation.

Replaces the SQLite edge table on the spatial path. An edge is stored once, in
the segment of the block that first produced it; both endpoints lie inside that
block's key bounds, so only blocks overlapping it can add incidences. Once no
such block remains, the segment is folded into the global edge counts and
released. Past the byte budget, the owner spills live segments to SQLite and
keeps both stores consulted, exactly like the seam vertex index.
"""

import numpy as np

from services.seam_vertex_index import last_overlapping_block

SEAM_EDGE_RECORD_BYTES = 16 + 3 * 8
_EDGE_KEY = np.dtype((np.void, 16))


def edge_keys(edges):
    return np.ascontiguousarray(edges, dtype=np.int64).view(_EDGE_KEY).ravel()


def edge_counts(counts, balances):
    """Return (total, open, non-manifold, inconsistent) incidence counts."""
    return np.array((len(counts), np.count_nonzero(counts == 1), np.count_nonzero(counts > 2),
                     np.count_nonzero((counts == 2) & (balances != 0))), dtype=np.int64)


class SeamEdgeIndex:
    def __init__(self, key_bounds, byte_budget):
        self.key_bounds = np.asarray(key_bounds, dtype=np.float64)
        self.byte_budget = int(byte_budget)
        self.segments = {}
        self.stored_bytes = 0
        self.peak_bytes = 0
        self.folded = np.zeros(4, dtype=np.int64)
        self.spilled = False

    def release_before(self, block):
        """Fold and drop segments that no block from *block* onward can extend."""
        for owner in [owner for owner, segment in self.segments.items() if segment[5] < block]:
            keys, _edges, counts, balances, _components, _last = self.segments.pop(owner)
            self.folded += edge_counts(counts, balances)
            self.stored_bytes -= len(keys) * SEAM_EDGE_RECORD_BYTES

    def upsert(self, block, edges, counts, balances, components):
        """Add incidences to stored edges; return (matched mask, unique component pairs).

        A matched edge takes the newest component, and every change records the
        (previous, current) pair once, as the SQLite trigger and its primary key did.
        """
        matched = np.zeros(len(edges), dtype=bool)
        pairs = []
        if not len(edges):
            return matched, np.empty((0, 2), dtype=np.int64)
        keys = edge_keys(edges)
        lower, upper = self.key_bounds[block]
        for owner, (segment_keys, _edges, segment_counts, segment_balances,
                    segment_components, _last) in self.segments.items():
            owner_lower, owner_upper = self.key_bounds[owner]
            if np.any(owner_upper < lower) or np.any(owner_lower > upper):
                continue
            pending = np.flatnonzero(~matched)
            if not len(pending):
                break
            position = np.minimum(np.searchsorted(segment_keys, keys[pending]), len(segment_keys) - 1)
            hit = segment_keys[position] == keys[pending]
            rows, targets = pending[hit], position[hit]
            matched[rows] = True
            segment_counts[targets] += counts[rows]
            segment_balances[targets] += balances[rows]
            previous = segment_components[targets]
            changed = previous != components[rows]
            pairs.append(np.column_stack((previous[changed], components[rows][changed])))
            segment_components[targets] = components[rows]
        if not pairs:
            return matched, np.empty((0, 2), dtype=np.int64)
        return matched, np.unique(np.concatenate(pairs).astype(np.int64), axis=0)

    def add(self, block, edges, counts, balances, components):
        """Store one block's new seam edges; keys must not exist anywhere yet."""
        if not len(edges):
            return
        keys = edge_keys(edges)
        order = np.argsort(keys)
        self.segments[block] = (keys[order], np.asarray(edges, dtype=np.int64)[order],
                                np.array(counts, dtype=np.int64)[order], np.array(balances, dtype=np.int64)[order],
                                np.array(components, dtype=np.int64)[order],
                                last_overlapping_block(self.key_bounds, block))
        self.stored_bytes += len(keys) * SEAM_EDGE_RECORD_BYTES
        self.peak_bytes = max(self.peak_bytes, self.stored_bytes)

    def over_budget(self):
        return self.stored_bytes > self.byte_budget

    def drain(self):
        """Yield and remove every live segment as (edges, counts, balances, components)."""
        for owner in sorted(self.segments):
            _keys, edges, counts, balances, components, _last = self.segments.pop(owner)
            yield edges, counts, balances, components
        self.stored_bytes = 0
        self.spilled = True

    def counts(self):
        """Folded plus live incidence counts, without releasing anything."""
        total = self.folded.copy()
        for _keys, _edges, counts, balances, _components, _last in self.segments.values():
            total += edge_counts(counts, balances)
        return total


class ComponentForest:
    """Union-find over block-local components with SQLite's union-by-size rule."""

    def __init__(self):
        self.parent = np.empty(0, dtype=np.int64)
        self.size = np.empty(0, dtype=np.int64)
        self.count = 0

    def extend(self, number):
        start = self.count
        self.count += int(number)
        if self.count > len(self.parent):
            capacity = max(self.count, 2 * len(self.parent), 1024)
            self.parent = np.resize(self.parent, capacity)
            self.size = np.resize(self.size, capacity)
        self.parent[start:self.count] = np.arange(start, self.count)
        self.size[start:self.count] = 1

    def root(self, component):
        path = []
        while self.parent[component] != component:
            path.append(component)
            component = int(self.parent[component])
        for child in path:
            self.parent[child] = component
        return component

    def union(self, first, second):
        """Join two components; return True when they were separate."""
        a, b = self.root(first), self.root(second)
        if a == b:
            return False
        if self.size[a] < self.size[b]:
            a, b = b, a
        self.parent[b] = a
        self.size[a] += self.size[b]
        return True
