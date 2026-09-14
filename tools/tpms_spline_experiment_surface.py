"""Construct and independently sample a regular Schwarz P graph patch."""

import numpy as np
from OCP.GeomAPI import GeomAPI_PointsToBSplineSurface, GeomAPI_ProjectPointOnSurf
from OCP.TColStd import TColStd_Array2OfReal
from OCP.gp import gp_Pnt

from tools.tpms_spline_experiment_constants import CELL_SIZE_MM, PHASE_CENTER, PHASE_HALF_WIDTH


def surface_grid(size):
    """Sample cos(X)+cos(Y)+cos(Z)=0 away from graph singularities."""
    phases = np.linspace(PHASE_CENTER - PHASE_HALF_WIDTH, PHASE_CENTER + PHASE_HALF_WIDTH, size)
    x, y = np.meshgrid(phases, phases, indexing="ij")
    z = np.arccos(-np.cos(x) - np.cos(y))
    return np.stack((x, y, z), axis=-1) * CELL_SIZE_MM / (2 * np.pi)


def fit_surface(grid):
    """Interpolate a cubic C2 B-spline over the regular four-sided grid."""
    size = len(grid)
    heights = TColStd_Array2OfReal(1, size, 1, size)
    for row in range(size):
        for column in range(size):
            heights.SetValue(row + 1, column + 1, float(grid[row, column, 2]))
    fitter = GeomAPI_PointsToBSplineSurface()
    start, spacing = float(grid[0, 0, 0]), float(grid[1, 0, 0] - grid[0, 0, 0])
    fitter.Interpolate(heights, start, spacing, start, spacing)
    if not fitter.IsDone():
        raise RuntimeError("B-spline interpolation failed")
    return fitter.Surface()


def sampled_distances(surface, grid):
    """Measure one-way closest distances at independent analytic sample points."""
    distances = []
    for point in grid.reshape(-1, 3):
        projection = GeomAPI_ProjectPointOnSurf(gp_Pnt(*map(float, point)), surface)
        if not projection.IsDone() or projection.NbPoints() == 0:
            raise RuntimeError("Independent surface projection failed")
        distances.append(projection.LowerDistance())
    return np.asarray(distances)


def quad_faces(size):
    """Return consistently ordered quad indices for the sampled patch."""
    return np.asarray([(r * size + c, (r + 1) * size + c,
                        (r + 1) * size + c + 1, r * size + c + 1)
                       for r in range(size - 1) for c in range(size - 1)])

