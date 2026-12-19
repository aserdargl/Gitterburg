"""Fit one equation-projected cubic B-spline patch per quad and sew them."""

import numpy as np
from OCP.Approx import Approx_IsoParametric
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_Sewing
from OCP.GeomAPI import GeomAPI_PointsToBSplineSurface
from OCP.TColgp import TColgp_Array2OfPnt
from OCP.gp import gp_Pnt

from tools.tpms_equation_step_constants import (
    DEVIATION_SAMPLES_PER_PATCH, FACE_TOLERANCE_MM, SAMPLES_PER_PATCH, SEWING_TOLERANCE_MM,
)


def patch_grids(field, vertices, quads, size=SAMPLES_PER_PATCH):
    """Bilinear quad samples projected onto the surface; shared edges are bitwise canonical."""
    t = np.linspace(0.0, 1.0, size)
    c00, c10, c11, c01 = (vertices[quads[:, i]] for i in range(4))
    u, v = t[:, None, None], t[None, :, None]
    grids = ((1 - u) * (1 - v))[None] * c00[:, None, None] + (u * (1 - v))[None] * c10[:, None, None]
    grids = grids + (u * v)[None] * c11[:, None, None] + ((1 - u) * v)[None] * c01[:, None, None]
    grids = field.project(grids)
    _canonical_edges(field, vertices, quads, grids, t)
    return grids


def _canonical_edges(field, vertices, quads, grids, t):
    """Recompute each edge row from the lower vertex id so neighbours share points."""
    rows = ((0, 1, np.s_[:, 0]), (1, 2, np.s_[-1, :]), (3, 2, np.s_[:, -1]), (0, 3, np.s_[0, :]))
    for start, end, where in rows:
        a, b = quads[:, start], quads[:, end]
        low, high = np.minimum(a, b), np.maximum(a, b)
        points = vertices[low][:, None] + t[None, :, None] * (vertices[high] - vertices[low])[:, None]
        points = field.project(points)
        points = np.where((a > b)[:, None, None], points[:, ::-1], points)
        points[:, 0], points[:, -1] = vertices[a], vertices[b]
        for index in range(len(quads)):
            grids[index][where] = points[index]


def fit_surfaces(grids):
    """Interpolate each sample grid with a clamped cubic B-spline surface."""
    return tuple(_fit(grid) for grid in grids)


def _fit(grid):
    size = len(grid)
    points = TColgp_Array2OfPnt(1, size, 1, size)
    for row in range(size):
        for column in range(size):
            points.SetValue(row + 1, column + 1, gp_Pnt(*map(float, grid[row, column])))
    fitter = GeomAPI_PointsToBSplineSurface()
    fitter.Interpolate(points, Approx_IsoParametric)
    if not fitter.IsDone():
        raise ValueError("B-spline interpolation failed.")
    return fitter.Surface()


def surface_deviation(field, surfaces, size=DEVIATION_SAMPLES_PER_PATCH):
    """Largest first-order distance from dense spline samples to the equation surface."""
    samples = np.asarray([_evaluate(surface, size) for surface in surfaces])
    return float(field.distance_estimate(samples).max())


def _evaluate(surface, size):
    u0, u1, v0, v1 = surface.Bounds()
    return [[surface.Value(float(u), float(v)).Coord() for v in np.linspace(v0, v1, size)]
            for u in np.linspace(u0, u1, size)]


def sewn_shell(surfaces, tolerance=SEWING_TOLERANCE_MM):
    """Sew all patch faces; report free and multiple edges."""
    sewing = BRepBuilderAPI_Sewing(tolerance)
    for surface in surfaces:
        sewing.Add(BRepBuilderAPI_MakeFace(surface, FACE_TOLERANCE_MM).Face())
    sewing.Perform()
    return sewing.SewedShape(), dict(free_edges=sewing.NbFreeEdges(), multiple_edges=sewing.NbMultipleEdges(),
                                     degenerated_shapes=sewing.NbDegeneratedShapes())
