"""Deterministic porous fields in cell coordinates, independent of block bounds."""

from functools import lru_cache

import numpy as np
from scipy.spatial import cKDTree

POROUS_MORPH = ("Voronoi Cell", "Stochastic Foam", "Gaussian Random Field")


@lru_cache(maxsize=8)
def _sites(seed):
    # One jittered nucleus per cell in a periodic four-cell supercell.
    rng = np.random.default_rng(seed)
    sites = np.indices((4, 4, 4)).reshape(3, -1).T + rng.uniform(.05, .95, (64, 3))
    return cKDTree(sites, boxsize=4.)


def porous_distance(name, angles, seed):
    """Nominal sheet distance in cell units, or edge distance for open foam."""
    coords = [a / (2 * np.pi) for a in angles]
    if name == "Gaussian Random Field":
        # Spectral synthesis with seeded directions and random phases.
        rng = np.random.default_rng(seed)
        vectors = rng.normal(size=(24, 3))
        vectors /= np.linalg.norm(vectors, axis=1)[:, None]
        field = 0.
        for vector, phase in zip(vectors, rng.uniform(0, 2*np.pi, len(vectors))):
            field = field + np.cos(sum(v*a for v, a in zip(vector, angles)) + phase)
        return np.abs(field) / (2*np.pi*np.sqrt(len(vectors)/2))
    shape = np.broadcast_shapes(*(c.shape for c in coords))
    result = np.empty(shape)
    flat = [np.broadcast_to(c, shape).flat for c in coords]
    for start in range(0, result.size, 65536):
        part = slice(start, start + 65536)
        points = np.column_stack([c[part] for c in flat])
        distances = _sites(seed).query(points, k=3 if name == "Stochastic Foam" else 2)[0]
        # Two equidistant nuclei define walls, three define foam edges.
        result.flat[part] = (distances[:, -1] - distances[:, 0]) / 2
    return result
