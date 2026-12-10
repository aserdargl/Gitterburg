"""In-memory index of welded seam vertices for partitioned mesh validation.

Each block's newly assigned seam vertices form one sorted segment. A segment
is released once no later block's key bounds can overlap the block that wrote
it. Keys are unique across all segments, so lookups give the same records as
the SQLite vertex table they replace. When the live segments exceed the byte
budget, the owner spills them to SQLite and keeps both stores consulted.
"""

import numpy as np

SEAM_VERTEX_RECORD_BYTES = 24 + 8 + 3 * 8


def last_overlapping_block(key_bounds, block):
    """Return the last later block whose key bounds overlap *block*, or *block* itself."""
    lower, upper = key_bounds[block]
    overlaps = np.all((key_bounds[:, 1] >= lower) & (key_bounds[:, 0] <= upper), axis=1)
    overlaps[:block + 1] = False
    readers = np.flatnonzero(overlaps)
    return int(readers[-1]) if len(readers) else block


class SeamVertexIndex:
    def __init__(self, key_bounds, byte_budget):
        self.key_bounds = np.asarray(key_bounds, dtype=np.float64)
        self.byte_budget = int(byte_budget)
        self.segments = {}
        self.stored_bytes = 0
        self.peak_bytes = 0
        self.spilled = False

    def release_before(self, block):
        """Drop segments that no block from *block* onward can reference."""
        for owner in [owner for owner, segment in self.segments.items() if segment[4] < block]:
            self.stored_bytes -= self.segments.pop(owner)[0].size * SEAM_VERTEX_RECORD_BYTES

    def add(self, block, keys, ids, points):
        """Store one block's new seam records; *keys* must already be sorted."""
        if not len(keys):
            return
        lower, upper = self.key_bounds[block]
        last_reader = last_overlapping_block(self.key_bounds, block)
        self.segments[block] = (np.array(keys), np.array(ids, dtype=np.int64),
                                np.array(points, dtype=np.float64), (lower, upper), last_reader)
        self.stored_bytes += len(keys) * SEAM_VERTEX_RECORD_BYTES
        self.peak_bytes = max(self.peak_bytes, self.stored_bytes)

    def over_budget(self):
        return self.stored_bytes > self.byte_budget

    def drain(self):
        """Yield and remove every live segment as (keys, ids, points)."""
        for owner in sorted(self.segments):
            keys, ids, points, _bounds, _last = self.segments.pop(owner)
            yield keys, ids, points
        self.stored_bytes = 0
        self.spilled = True

    def lookup(self, keys, rounded):
        """Return (found mask, ids, points) for *keys* against all live segments."""
        found = np.zeros(len(keys), dtype=bool)
        ids = np.empty(len(keys), dtype=np.int64)
        points = np.empty((len(keys), 3), dtype=np.float64)
        if not len(keys) or not self.segments:
            return found, ids, points
        low, high = rounded.min(axis=0), rounded.max(axis=0)
        for segment_keys, segment_ids, segment_points, (lower, upper), _last in self.segments.values():
            if np.any(upper < low) or np.any(lower > high):
                continue
            pending = np.flatnonzero(~found)
            if not len(pending):
                break
            query = keys[pending]
            position = np.minimum(np.searchsorted(segment_keys, query), len(segment_keys) - 1)
            matched = segment_keys[position] == query
            hits = pending[matched]
            found[hits] = True
            ids[hits] = segment_ids[position[matched]]
            points[hits] = segment_points[position[matched]]
        return found, ids, points
