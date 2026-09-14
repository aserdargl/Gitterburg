"""Cover the Schwarz P zero-level cell with 48 compatible four-sided patches."""

from itertools import product

import numpy as np
from OCP.Approx import Approx_IsoParametric
from OCP.GeomAPI import GeomAPI_PointsToBSplineSurface
from OCP.TColgp import TColgp_Array2OfPnt
from OCP.gp import gp_Pnt

from tools.tpms_cell_experiment_constants import CELL_SIZE_MM, HEXAGON_VERTICES


def patch_grid(index, reflection, size):
    """Map a cosine-space hexagon sector into one physical octant of the cell."""
    vertices = np.asarray(HEXAGON_VERTICES, dtype=float)
    corner = vertices[index]
    previous = (corner + vertices[(index - 1) % len(vertices)]) / 2
    following = (corner + vertices[(index + 1) % len(vertices)]) / 2
    u, v = np.meshgrid(np.linspace(0, 1, size), np.linspace(0, 1, size), indexing="ij")
    u, v = np.sin(np.pi * u / 2) ** 2, np.sin(np.pi * v / 2) ** 2
    cosine = ((1 - u) * (1 - v))[..., None] * corner + (u * (1 - v))[..., None] * following
    cosine += ((1 - u) * v)[..., None] * previous
    phases = np.arccos(np.clip(cosine, -1, 1))
    phases = np.where(np.asarray(reflection), 2 * np.pi - phases, phases)
    return phases * CELL_SIZE_MM / (2 * np.pi)


def patch_descriptors():
    """Return all sectors in all eight reflected octants."""
    return tuple((index, reflection) for reflection in product((False, True), repeat=3)
                 for index in range(len(HEXAGON_VERTICES)))


def fit_patch(grid):
    """Use uniform tensor interpolation so adjacent sampled borders stay compatible."""
    size = len(grid)
    points = TColgp_Array2OfPnt(1, size, 1, size)
    for row in range(size):
        for column in range(size):
            points.SetValue(row + 1, column + 1, gp_Pnt(*map(float, grid[row, column])))
    fitter = GeomAPI_PointsToBSplineSurface()
    fitter.Interpolate(points, Approx_IsoParametric)
    if not fitter.IsDone():
        raise RuntimeError("Full-cell patch interpolation failed")
    return fitter.Surface()

