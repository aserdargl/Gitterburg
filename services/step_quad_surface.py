"""Build an exact tensor-product bilinear B-spline from four stored vertices."""

from OCP.Geom import Geom_BSplineSurface
from OCP.TColgp import TColgp_Array2OfPnt
from OCP.TColStd import TColStd_Array1OfInteger, TColStd_Array1OfReal

from services.step_indexed_topology import cad_point
from services.step_quad_constants import QUAD_DEGREE, QUAD_KNOTS, QUAD_MULTIPLICITY


def bilinear_quad_surface(points):
    """Keep all four boundary edges straight while fitting a curved quad interior."""
    poles = TColgp_Array2OfPnt(1, 2, 1, 2)
    for point, (row, column) in zip(points, ((1, 1), (2, 1), (2, 2), (1, 2))):
        poles.SetValue(row, column, cad_point(point))
    knots, multiplicities = _parameters()
    return Geom_BSplineSurface(poles, knots, knots, multiplicities, multiplicities, QUAD_DEGREE, QUAD_DEGREE)


def _parameters():
    knots = TColStd_Array1OfReal(1, len(QUAD_KNOTS))
    multiplicities = TColStd_Array1OfInteger(1, len(QUAD_KNOTS))
    for index, value in enumerate(QUAD_KNOTS, start=1):
        knots.SetValue(index, value)
        multiplicities.SetValue(index, QUAD_MULTIPLICITY)
    return knots, multiplicities

