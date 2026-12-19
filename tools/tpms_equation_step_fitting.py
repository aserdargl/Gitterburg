"""Fewest-pole least-squares B-spline fitting of equation-projected sample grids."""

import numpy as np
from OCP.Geom import Geom_BSplineSurface
from OCP.TColgp import TColgp_Array2OfPnt
from OCP.TColStd import TColStd_Array1OfInteger, TColStd_Array1OfReal
from OCP.gp import gp_Pnt
from scipy.interpolate import BSpline


def fit_block(field, grid, tolerance: float):
    """Fewest-pole clamped cubic least-squares fit within ``tolerance`` of samples and equation."""
    rows, columns = grid.shape[:2]
    params_u, params_v = _chord_parameters(grid), _chord_parameters(grid.transpose(1, 0, 2))
    counts_u, counts_v = min(4, rows), min(4, columns)
    while True:
        poles, knots_u, knots_v = _least_squares(grid, params_u, params_v, counts_u, counts_v)
        error = _fit_error(field, grid, poles, (params_u, knots_u), (params_v, knots_v))
        if error <= tolerance or (counts_u, counts_v) == (rows, columns):
            return _cad_surface(poles, knots_u, knots_v), error
        counts_u = min(rows, max(counts_u + 1, int(counts_u * 1.3)))
        counts_v = min(columns, max(counts_v + 1, int(counts_v * 1.3)))


def _chord_parameters(grid):
    """Average normalized chord length along the first axis."""
    lengths = np.linalg.norm(np.diff(grid, axis=0), axis=-1)
    cumulative = np.vstack((np.zeros((1, grid.shape[1])), np.cumsum(lengths, axis=0)))
    return (cumulative / cumulative[-1]).mean(axis=1)


def _knots(params, count):
    """Clamped cubic knots by de Boor averaging of the parameters (count poles)."""
    if count == len(params):
        interior = np.convolve(params, np.ones(3) / 3, mode="valid")[1:-1]
    else:
        interior = np.quantile(params, np.linspace(0.0, 1.0, count - 2)[1:-1])
    return np.concatenate((np.zeros(4), interior, np.ones(4)))


def _basis(params, knots):
    return BSpline.design_matrix(np.clip(params, 0.0, 1.0), knots, 3).toarray()


def _least_squares(grid, params_u, params_v, counts_u, counts_v):
    knots_u, knots_v = _knots(params_u, counts_u), _knots(params_v, counts_v)
    left = np.linalg.pinv(_basis(params_u, knots_u))
    right = np.linalg.pinv(_basis(params_v, knots_v))
    return np.einsum("iu,uvc,jv->ijc", left, grid, right), knots_u, knots_v


def _dense(params):
    middle = (params[:-1] + params[1:]) / 2
    return np.sort(np.concatenate((params, middle)))


def _evaluate(poles, u, v):
    (params_u, knots_u), (params_v, knots_v) = u, v
    return np.einsum("ui,ijc,vj->uvc", _basis(params_u, knots_u), poles, _basis(params_v, knots_v))


def _fit_error(field, grid, poles, u, v):
    residual = float(np.linalg.norm(_evaluate(poles, u, v) - grid, axis=-1).max())
    dense = _evaluate(poles, (_dense(u[0]), u[1]), (_dense(v[0]), v[1]))
    return max(residual, float(field.distance_estimate(dense).max()))


def _cad_surface(poles, knots_u, knots_v):
    net = TColgp_Array2OfPnt(1, poles.shape[0], 1, poles.shape[1])
    for i in range(poles.shape[0]):
        for j in range(poles.shape[1]):
            net.SetValue(i + 1, j + 1, gp_Pnt(*map(float, poles[i, j])))
    (uk, um), (vk, vm) = _cad_knots(knots_u), _cad_knots(knots_v)
    return Geom_BSplineSurface(net, uk, vk, um, vm, 3, 3)


def _cad_knots(knots):
    values, counts = np.unique(knots, return_counts=True)
    cad_values, multiplicities = TColStd_Array1OfReal(1, len(values)), TColStd_Array1OfInteger(1, len(values))
    for index, (value, count) in enumerate(zip(values, counts), start=1):
        cad_values.SetValue(index, float(value))
        multiplicities.SetValue(index, int(count))
    return cad_values, multiplicities


def pole_count(surface):
    return surface.NbUPoles() * surface.NbVPoles()

