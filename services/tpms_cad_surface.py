"""Fit and inspect B-spline patches directly from the analytic TPMS atlas."""

import numpy as np
from OCP.Approx import Approx_IsoParametric
from OCP.GeomAPI import GeomAPI_PointsToBSplineSurface
from OCP.TColgp import TColgp_Array2OfPnt
from OCP.gp import gp_Pnt

from services.tpms_cad_atlas import tpms_patch_grid


def fit_tpms_surfaces(descriptors, cell_size: float, grid_size: int):
    """Fit compatible B-spline patches directly from analytic chart points."""
    return tuple(_fit_surface(tpms_patch_grid(index, reflection, grid_size, cell_size))
                 for index, reflection in descriptors)


def sampled_surface_deviation(surfaces, descriptors, cell_size: float, size: int) -> float:
    """Return the largest independently sampled analytic-to-spline distance."""
    errors = (_patch_errors(surface, descriptor, cell_size, size)
              for surface, descriptor in zip(surfaces, descriptors))
    return max(float(error.max()) for error in errors)


def _fit_surface(grid):
    size = len(grid)
    points = TColgp_Array2OfPnt(1, size, 1, size)
    for row in range(size):
        for column in range(size):
            points.SetValue(row + 1, column + 1, gp_Pnt(*map(float, grid[row, column])))
    fitter = GeomAPI_PointsToBSplineSurface()
    fitter.Interpolate(points, Approx_IsoParametric)
    if not fitter.IsDone():
        raise ValueError("TPMS B-spline interpolation failed.")
    return fitter.Surface()


def _patch_errors(surface, descriptor, cell_size, size):
    reference = tpms_patch_grid(*descriptor, size, cell_size)
    return np.linalg.norm(_evaluate_surface(surface, size) - reference, axis=-1)


def _evaluate_surface(surface, size):
    u0, u1, v0, v1 = surface.Bounds()
    return np.asarray([[surface.Value(float(u), float(v)).Coord()
                        for v in np.linspace(v0, v1, size)]
                       for u in np.linspace(u0, u1, size)])

