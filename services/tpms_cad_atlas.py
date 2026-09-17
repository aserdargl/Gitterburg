"""Analytic four-sided atlas for the Schwarz Primitive zero-level surface."""

from itertools import product

import numpy as np

from services.tpms_cad_constants import TPMS_CAD_HEXAGON_VERTICES


def tpms_patch_descriptors():
    """Return the 48 reflected sectors covering one periodic cell."""
    reflections = product((False, True), repeat=3)
    return tuple((index, reflection) for reflection in reflections
                 for index in range(len(TPMS_CAD_HEXAGON_VERTICES)))


def tpms_patch_grid(index: int, reflection, size: int, cell_size: float):
    """Evaluate one exact Schwarz Primitive chart without a triangle mesh."""
    vertices = np.asarray(TPMS_CAD_HEXAGON_VERTICES, dtype=float)
    corner = vertices[index]
    previous = (corner + vertices[(index - 1) % len(vertices)]) / 2
    following = (corner + vertices[(index + 1) % len(vertices)]) / 2
    u, v = _parameters(size)
    cosine = _cosine_grid(corner, previous, following, u, v)
    phases = np.arccos(np.clip(cosine, -1, 1))
    phases = np.where(np.asarray(reflection), 2 * np.pi - phases, phases)
    return phases * cell_size / (2 * np.pi)


def _parameters(size):
    values = np.linspace(0, 1, size)
    u, v = np.meshgrid(values, values, indexing="ij")
    return np.sin(np.pi * u / 2) ** 2, np.sin(np.pi * v / 2) ** 2


def _cosine_grid(corner, previous, following, u, v):
    grid = ((1 - u) * (1 - v))[..., None] * corner
    grid += (u * (1 - v))[..., None] * following
    grid += ((1 - u) * v)[..., None] * previous
    return grid

