"""Explicit edge parameter curves keep shared straight edges valid on spline faces."""

import numpy as np
from OCP.Geom2d import Geom2d_BSplineCurve
from OCP.TColgp import TColgp_Array1OfPnt2d
from OCP.TColStd import TColStd_Array1OfInteger, TColStd_Array1OfReal
from OCP.gp import gp_Pnt2d

from services.step_quad_constants import QUAD_DEGREE, QUAD_MULTIPLICITY, QUAD_PCURVE_TOLERANCE, QUAD_UV_CORNERS


def attach_quad_pcurves(face, indices, points, edges, builder):
    """Respect each shared edge's native orientation and physical parameter range."""
    for index, start in enumerate(indices):
        following = (index + 1) % len(indices)
        end = indices[following]
        first, last = QUAD_UV_CORNERS[index], QUAD_UV_CORNERS[following]
        if start > end:
            first, last = last, first
        length = float(np.linalg.norm(points[following] - points[index]))
        curve = _parameter_curve(first, last, length)
        edge = edges[(min(int(start), int(end)), max(int(start), int(end)))]
        builder.UpdateEdge(edge, curve, face, QUAD_PCURVE_TOLERANCE)


def _parameter_curve(first, last, length):
    poles = TColgp_Array1OfPnt2d(1, 2)
    knots = TColStd_Array1OfReal(1, 2)
    multiplicities = TColStd_Array1OfInteger(1, 2)
    poles.SetValue(1, gp_Pnt2d(*first))
    poles.SetValue(2, gp_Pnt2d(*last))
    knots.SetValue(1, 0.)
    knots.SetValue(2, length)
    multiplicities.SetValue(1, QUAD_MULTIPLICITY)
    multiplicities.SetValue(2, QUAD_MULTIPLICITY)
    return Geom2d_BSplineCurve(poles, knots, multiplicities, QUAD_DEGREE)

