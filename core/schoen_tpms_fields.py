"""Periodic signed-distance fields sampled from Schoen's minimal surfaces."""

from functools import lru_cache
from itertools import permutations

import numpy as np

from resources import resource_path

_FIELD_ASSET = "assets/tpms/schoen_fields.npz"
_OCTANT_STEPS = 64
_DISTANCE_SCALE = np.float32(100_000)


@lru_cache(maxsize=2)
def _sampled_octant(surface: str) -> np.ndarray:
    # The asset stores one wedge of the cubic octant, with i >= j >= k.
    size = _OCTANT_STEPS + 1
    i, j, k = np.ogrid[:size, :size, :size]
    indices = np.nonzero((i >= j) & (j >= k))
    with np.load(resource_path(_FIELD_ASSET)) as archive:
        distances = archive[surface].astype(np.float32) / _DISTANCE_SCALE
    octant = np.empty((size, size, size), dtype=np.float32)
    for permutation in permutations(indices):
        octant[permutation] = distances
    octant.setflags(write=False)
    return octant


def _sample(surface: str, x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
    from scipy.ndimage import map_coordinates

    grids = np.broadcast_arrays(x, y, z)
    coordinates = np.empty((3, grids[0].size), dtype=np.float32)
    for axis, grid in enumerate(grids):
        # Mirror into the positive octant of the 2*pi-periodic phase cell.
        wrapped = np.remainder(grid + np.pi, 2 * np.pi) - np.pi
        coordinates[axis] = (np.abs(wrapped) * (_OCTANT_STEPS / np.pi)).ravel()
    return map_coordinates(
        _sampled_octant(surface), coordinates, order=1, mode="nearest", prefilter=False,
    ).reshape(grids[0].shape)


def batwing_field(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Evaluate the periodic signed distance for Schoen Batwing, genus 25."""
    return _sample("batwing", x, y, z)


def manta_field(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Evaluate the periodic signed distance for Schoen Manta, genus 19."""
    return _sample("manta", x, y, z)
