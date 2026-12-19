"""Surface-nets quad layout of a TPMS iso-surface, projected onto the equation."""

from itertools import product

import numpy as np

from tools.tpms_equation_step_constants import MARGIN_CELLS, SMOOTHING_ITERATIONS

GRID_SHIFT_FRACTION = 0.1234
CORNERS = np.array(list(product((0, 1), repeat=3)))


def surface_net(field, box_size, resolution: int, shift: float = GRID_SHIFT_FRACTION):
    """Return projected vertices, quads and topology diagnostics covering the box."""
    spacing = field.cell_size / resolution
    origin = -MARGIN_CELLS * spacing + shift * spacing
    counts = [int(np.ceil((size - 2 * origin) / spacing)) + 1 for size in box_size]
    axes = [origin + spacing * np.arange(count) for count in counts]
    points = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1)
    values = field.value(points)
    vertex_ids, vertices = _cell_vertices(points, values)
    quads = _quads(values, vertex_ids)
    vertices = field.project(vertices)
    diagnostics = _edge_diagnostics(quads)
    vertices = _smooth(field, vertices, quads, diagnostics.pop("pinned"))
    quads = _quads_near_box(vertices, quads, box_size, spacing)
    return vertices, quads, dict(diagnostics, grid_spacing_mm=spacing, quad_count=len(quads))


def _cell_vertices(points, values):
    """Average the edge crossings inside every sign-changing grid cell."""
    shape = tuple(n - 1 for n in values.shape)
    sums, hits = np.zeros(shape + (3,)), np.zeros(shape)
    for axis in range(3):
        low = [slice(None)] * 3
        high = [slice(None)] * 3
        low[axis], high[axis] = slice(0, -1), slice(1, None)
        f0, f1 = values[tuple(low)], values[tuple(high)]
        crossing = (f0 < 0) != (f1 < 0)
        t = np.where(crossing, f0 / np.where(crossing, f0 - f1, 1.0), 0.0)
        location = points[tuple(low)] + t[..., None] * (points[tuple(high)] - points[tuple(low)])
        for offset in product((0, 1), repeat=2):
            _scatter_edge(sums, hits, crossing, location, axis, offset)
    active = hits > 0
    ids = np.full(shape, -1, dtype=np.int64)
    ids[active] = np.arange(int(active.sum()))
    return ids, sums[active] / hits[active][:, None]


def _scatter_edge(sums, hits, crossing, location, axis, offset):
    """Add one edge family to the cells sharing it (edge lies on cell side 0/1)."""
    others = [a for a in range(3) if a != axis]
    source, target = [slice(None)] * 3, [slice(None)] * 3
    for other, side in zip(others, offset):
        source[other] = slice(1, None) if side else slice(0, -1)
    source, target = tuple(source), tuple(target)
    mask = crossing[source]
    sums[target][mask] += location[source][mask]
    hits[target][mask] += 1


def _quads(values, ids):
    """One quad per sign-changing grid edge whose four neighbour cells exist."""
    quads = []
    inside = values < 0
    for axis in range(3):
        b, c = (axis + 1) % 3, (axis + 2) % 3
        low = [slice(None)] * 3
        high = [slice(None)] * 3
        low[axis], high[axis] = slice(0, -1), slice(1, None)
        crossing = inside[tuple(low)] != inside[tuple(high)]
        flip = inside[tuple(low)]
        for index in np.argwhere(crossing):
            j, k = index[b], index[c]
            if not (1 <= j <= ids.shape[b] - 1 and 1 <= k <= ids.shape[c] - 1):
                continue
            cells = []
            for dj, dk in ((1, 1), (0, 1), (0, 0), (1, 0)):
                cell = index.copy()
                cell[b], cell[c] = j - dj, k - dk
                cells.append(ids[tuple(cell)])
            quads.append(cells[::-1] if flip[tuple(index)] else cells)
    return np.asarray(quads, dtype=np.int64)


def _edge_diagnostics(quads):
    edges = np.sort(np.stack([quads, np.roll(quads, -1, axis=1)], axis=-1).reshape(-1, 2), axis=1)
    unique, counts = np.unique(edges, axis=0, return_counts=True)
    pinned = np.unique(unique[counts == 1])
    return dict(open_edges=int((counts == 1).sum()), nonmanifold_edges=int((counts > 2).sum()),
                degenerate_quads=int(sum(len(set(q)) < 4 for q in quads)), pinned=pinned)


def _smooth(field, vertices, quads, pinned):
    """Tangential-ish Laplacian relaxation, re-projected; mesh border stays fixed."""
    edges = np.stack([quads, np.roll(quads, -1, axis=1)], axis=-1).reshape(-1, 2)
    edges = np.unique(np.sort(edges, axis=1), axis=0)
    movable = np.ones(len(vertices), dtype=bool)
    movable[pinned] = False
    for _ in range(SMOOTHING_ITERATIONS):
        sums, degree = np.zeros_like(vertices), np.zeros(len(vertices))
        np.add.at(sums, edges[:, 0], vertices[edges[:, 1]])
        np.add.at(sums, edges[:, 1], vertices[edges[:, 0]])
        np.add.at(degree, edges.ravel(), 1)
        target = 0.5 * vertices + 0.5 * sums / np.maximum(degree, 1)[:, None]
        vertices = np.where(movable[:, None], field.project(target), vertices)
    return vertices


def _quads_near_box(vertices, quads, box_size, spacing):
    corners = vertices[quads]
    lower, upper = corners.min(axis=1), corners.max(axis=1)
    pad = 0.5 * spacing
    keep = np.all(upper >= -pad, axis=1) & np.all(lower <= np.asarray(box_size) + pad, axis=1)
    return quads[keep]
