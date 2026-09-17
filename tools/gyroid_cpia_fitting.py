"""Fit adjoining Gyroid patches with PIA and projected C2 constraints."""

import numpy as np
from scipy.interpolate import BSpline

from tools.gyroid_cpia_constants import (
    CONSTRAINED_PIA_RELAXATION, FIT_TOLERANCE_MM, MAX_ITERATIONS, SPLINE_DEGREE,
)


def open_uniform_knots(control_count):
    """Create a clamped uniform knot vector for the configured spline degree."""
    edge = np.zeros(SPLINE_DEGREE + 1, dtype=np.float64)
    interior_count = control_count - SPLINE_DEGREE - 1
    interior = np.linspace(0.0, 1.0, interior_count + 2, dtype=np.float64)[1:-1]
    return np.concatenate((edge, interior, edge + 1.0))


def basis_matrix(size, knots):
    """Evaluate all B-spline basis functions at uniform parameters."""
    parameters = np.linspace(0.0, 1.0, size, dtype=np.float64)
    return BSpline.design_matrix(parameters, knots, SPLINE_DEGREE).toarray()


def evaluate_surface(poles, basis_u, basis_v):
    """Evaluate a tensor-product B-spline surface."""
    return np.einsum("ui,ijc,vj->uvc", basis_u, poles, basis_v, optimize=True)


def fit_independent(samples, knots):
    """Apply classical PIA to one unconstrained tensor-product patch."""
    basis = basis_matrix(len(samples), knots)
    poles = samples.copy()
    for iteration in range(1, MAX_ITERATIONS + 1):
        residual = samples - evaluate_surface(poles, basis, basis)
        poles += residual
        if _maximum_norm(residual) <= FIT_TOLERANCE_MM:
            return poles, iteration
    raise RuntimeError("Independent PIA did not converge")


def fit_constrained(left_samples, right_samples, knots):
    """Apply PIA while projecting the shared control rows onto C0/C1/C2."""
    basis = basis_matrix(len(left_samples), knots)
    left, right = left_samples.copy(), right_samples.copy()
    for iteration in range(1, MAX_ITERATIONS + 1):
        left += CONSTRAINED_PIA_RELAXATION * (left_samples - evaluate_surface(left, basis, basis))
        right += CONSTRAINED_PIA_RELAXATION * (right_samples - evaluate_surface(right, basis, basis))
        left, right = constrain_seam(left, right, knots)
        if _fit_error(left, right, left_samples, right_samples, basis) <= FIT_TOLERANCE_MM:
            return left, right, iteration
    return left, right, MAX_ITERATIONS


def constrain_seam(left_poles, right_poles, knots):
    """Project adjoining clamped cubic patches onto exact C0/C1/C2 constraints."""
    left, right = left_poles.copy(), right_poles.copy()
    values = np.stack((left[-3], left[-2], left[-1], right[0], right[1], right[2]))
    matrix = _seam_constraint_matrix(knots, len(left))
    flattened = values.reshape(len(values), -1)
    correction = matrix.T @ np.linalg.solve(matrix @ matrix.T, matrix @ flattened)
    projected = (flattened - correction).reshape(values.shape)
    left[-3], left[-2], left[-1] = projected[:3]
    right[0], right[1], right[2] = projected[3:]
    return left, right


def _seam_constraint_matrix(knots, control_count):
    identity = np.eye(control_count, dtype=np.float64)
    spline = BSpline(knots, identity, SPLINE_DEGREE)
    rows = []
    for order in range(3):
        left = np.asarray(spline.derivative(order)(1.0))[-3:]
        right = np.asarray(spline.derivative(order)(0.0))[:3]
        rows.append(np.concatenate((left, -right)))
    return np.asarray(rows)


def seam_metrics(left_poles, right_poles, knots, sample_count=65):
    """Measure maximum C0, C1 and C2 mismatch along the shared seam."""
    basis_v = basis_matrix(sample_count, knots)
    metrics = {}
    for order, label in enumerate(("c0_mm", "c1_mm", "c2_mm")):
        left = _seam_values(left_poles, knots, basis_v, 1.0, order)
        right = _seam_values(right_poles, knots, basis_v, 0.0, order)
        metrics[label] = _maximum_norm(left - right)
    return metrics


def sampled_errors(poles, reference, knots):
    """Measure corresponding-point errors on an independent regular grid."""
    basis = basis_matrix(len(reference), knots)
    distances = np.linalg.norm(evaluate_surface(poles, basis, basis) - reference, axis=-1)
    return {"maximum_mm": float(distances.max()), "rms_mm": float(np.sqrt(np.mean(distances**2)))}


def _seam_values(poles, knots, basis_v, parameter, order):
    identity = np.eye(len(poles), dtype=np.float64)
    spline = BSpline(knots, identity, SPLINE_DEGREE)
    basis_u = np.asarray(spline.derivative(order)(parameter), dtype=np.float64)
    return np.einsum("i,ijc,vj->vc", basis_u, poles, basis_v, optimize=True)


def _fit_error(left, right, left_samples, right_samples, basis):
    left_error = left_samples - evaluate_surface(left, basis, basis)
    right_error = right_samples - evaluate_surface(right, basis, basis)
    return max(_maximum_norm(left_error), _maximum_norm(right_error))


def _maximum_norm(values):
    return float(np.linalg.norm(values, axis=-1).max())
