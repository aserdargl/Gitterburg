from __future__ import annotations

from dataclasses import dataclass
from textwrap import wrap

import numpy as np

from core.libraries import evaluate_custom_equation
from services.rbf_equation_field import evaluate_default_rbf_field

DEFAULT_ADVANCED_EQUATION = "sin(X)*cos(Y) + sin(Y)*cos(Z) + sin(Z)*cos(X)"
EQUATION_TYPE_IMPLICIT = "Implicit"
EQUATION_TYPE_RBF = "RBF"
EQUATION_TYPE_PARAMETRIC = "Parametric"
EQUATION_TYPE_DISCRETE = "Discrete"
ADVANCED_EQUATION_SAMPLE_POINTS = 44
_DOMAIN_MIN = -np.pi
_DOMAIN_MAX = np.pi
_WRAP_WIDTH = 48
_SURFACE_FRACTION = 0.015
_MIN_SURFACE_SAMPLES = 96
_GRADIENT_EPSILON = 1e-9


@dataclass(frozen=True)
class CurvatureStats:
    """Mean-curvature statistics sampled near an implicit level set."""

    sample_count: int
    mean: float
    mean_abs: float
    rms: float
    max_abs: float


@dataclass(frozen=True)
class DiagnosticCheck:
    """One TPMS condition check shown in the Equation workspace."""

    title: str
    result: str
    ok: bool


@dataclass(frozen=True)
class AdvancedEquationSummary:
    """Display data for a user-entered TPMS equation."""

    equation: str
    equation_type: str
    h_iso: float
    zero_stats: CurvatureStats
    checks: tuple[DiagnosticCheck, ...]
    error: str = ""


def advanced_equation_summary(equation: str, equation_type: str = EQUATION_TYPE_IMPLICIT) -> AdvancedEquationSummary:
    """Evaluate a custom implicit equation and return H diagnostics."""
    expression = (equation or "").strip() or DEFAULT_ADVANCED_EQUATION
    try:
        return _valid_summary(expression, equation_type)
    except Exception as exc:
        return _error_summary(expression, equation_type, str(exc))


def advanced_equation_text(summary: AdvancedEquationSummary) -> str:
    """Format the Advanced Equation diagnostic text."""
    if summary.error:
        return _error_text(summary)
    return "\n".join(_summary_lines(summary))


def _valid_summary(expression: str, equation_type: str) -> AdvancedEquationSummary:
    field = _sample_field(expression, equation_type)
    gradient_norm = _gradient_norm(field)
    curvature = _mean_curvature(field)
    stats = _level_stats(curvature, np.abs(field))
    return AdvancedEquationSummary(
        equation=expression,
        equation_type=equation_type,
        h_iso=0.0,
        zero_stats=stats,
        checks=_diagnostic_checks(field, gradient_norm, stats),
    )


def _sample_field(expression: str, equation_type: str) -> np.ndarray:
    if equation_type == EQUATION_TYPE_RBF:
        return _sample_rbf_field()
    if equation_type in {EQUATION_TYPE_PARAMETRIC, EQUATION_TYPE_DISCRETE}:
        raise ValueError(f"{equation_type} analysis is defined but not implemented yet.")
    return _sample_custom_field(expression)


def _error_summary(expression: str, equation_type: str, error: str) -> AdvancedEquationSummary:
    empty = CurvatureStats(0, 0.0, 0.0, 0.0, 0.0)
    return AdvancedEquationSummary(expression, equation_type, 0.0, empty, _error_checks(), error)


def advanced_equation_checks(summary: AdvancedEquationSummary) -> tuple[DiagnosticCheck, ...]:
    """Return TPMS condition checks for display."""
    return summary.checks


def _summary_lines(summary: AdvancedEquationSummary) -> list[str]:
    return [
        *_representation_lines(summary),
        "Surface: F(X,Y,Z) = H_iso",
        "",
        f"H_iso midsurface: {summary.h_iso:.6g}",
        "",
        "Mean-curvature near F=0:",
        *_stats_lines(summary.zero_stats),
    ]


def _representation_lines(summary: AdvancedEquationSummary) -> list[str]:
    if summary.equation_type == EQUATION_TYPE_RBF:
        return ["RBF implicit field:", "F(X,Y,Z) = sum(w_i*phi(||p-c_i||)) - C"]
    if summary.equation_type == EQUATION_TYPE_PARAMETRIC:
        return ["Parametric surface:", "(u,v) -> (X,Y,Z)"]
    if summary.equation_type == EQUATION_TYPE_DISCRETE:
        return ["Discrete surface:", "mesh / point cloud representation"]
    return ["Custom implicit equation:", *_wrapped_equation(summary.equation)]


def _sample_custom_field(expression: str) -> np.ndarray:
    axis = np.linspace(_DOMAIN_MIN, _DOMAIN_MAX, ADVANCED_EQUATION_SAMPLE_POINTS)
    x_grid, y_grid, z_grid = np.meshgrid(axis, axis, axis, indexing="ij")
    return evaluate_custom_equation(expression, x_grid, y_grid, z_grid)


def _sample_rbf_field() -> np.ndarray:
    axis = np.linspace(_DOMAIN_MIN, _DOMAIN_MAX, ADVANCED_EQUATION_SAMPLE_POINTS)
    x_grid, y_grid, z_grid = np.meshgrid(axis, axis, axis, indexing="ij")
    return evaluate_default_rbf_field(x_grid, y_grid, z_grid)


def _mean_curvature(field: np.ndarray) -> np.ndarray:
    step = (_DOMAIN_MAX - _DOMAIN_MIN) / (ADVANCED_EQUATION_SAMPLE_POINTS - 1)
    gx, gy, gz = np.gradient(field, step, step, step, edge_order=2)
    norm = _gradient_norm_from_components(gx, gy, gz) + _GRADIENT_EPSILON
    nx, ny, nz = gx / norm, gy / norm, gz / norm
    div_x = np.gradient(nx, step, axis=0, edge_order=2)
    div_y = np.gradient(ny, step, axis=1, edge_order=2)
    div_z = np.gradient(nz, step, axis=2, edge_order=2)
    return 0.5 * (div_x + div_y + div_z)


def _gradient_norm(field: np.ndarray) -> np.ndarray:
    step = (_DOMAIN_MAX - _DOMAIN_MIN) / (ADVANCED_EQUATION_SAMPLE_POINTS - 1)
    gx, gy, gz = np.gradient(field, step, step, step, edge_order=2)
    return _gradient_norm_from_components(gx, gy, gz)


def _gradient_norm_from_components(gx: np.ndarray, gy: np.ndarray, gz: np.ndarray) -> np.ndarray:
    return np.sqrt(gx * gx + gy * gy + gz * gz)


def _level_stats(curvature: np.ndarray, distance: np.ndarray) -> CurvatureStats:
    sample = _surface_sample(curvature, distance)
    return CurvatureStats(
        sample_count=int(sample.size),
        mean=float(np.mean(sample)),
        mean_abs=float(np.mean(np.abs(sample))),
        rms=float(np.sqrt(np.mean(sample * sample))),
        max_abs=float(np.max(np.abs(sample))),
    )


def _surface_sample(curvature: np.ndarray, distance: np.ndarray) -> np.ndarray:
    finite = np.isfinite(curvature) & np.isfinite(distance)
    values = curvature[finite]
    distances = distance[finite]
    count = _surface_sample_count(distances.size)
    indices = np.argpartition(distances, count - 1)[:count]
    return values[indices]


def _surface_sample_count(size: int) -> int:
    target = max(_MIN_SURFACE_SAMPLES, int(size * _SURFACE_FRACTION))
    return max(1, min(target, size))


def _stats_lines(stats: CurvatureStats) -> list[str]:
    return [
        f"n={stats.sample_count} | H_mean={stats.mean:.6g}",
        f"|H|mean={stats.mean_abs:.6g} | H_rms={stats.rms:.6g}",
        f"|H|max={stats.max_abs:.6g}",
    ]


def _diagnostic_checks(field: np.ndarray, gradient_norm: np.ndarray, stats: CurvatureStats) -> tuple[DiagnosticCheck, ...]:
    surface = _surface_check(field)
    periodic = _periodic_check(field)
    separation = _separation_check(field)
    smooth = _smoothness_check(field, gradient_norm)
    singular = _singularity_check(field, gradient_norm)
    minimal = DiagnosticCheck("Minimal", f"H_rms={stats.rms:.4g}", stats.rms <= 0.05)
    return surface, minimal, periodic, smooth, separation, singular


def _surface_check(field: np.ndarray) -> DiagnosticCheck:
    ok = float(np.nanmin(field)) <= 0.0 <= float(np.nanmax(field))
    result = "F=0 var" if ok else "F=0 yok"
    return DiagnosticCheck("Surface", result, ok)


def _periodic_check(field: np.ndarray) -> DiagnosticCheck:
    scale = max(float(np.nanmax(field) - np.nanmin(field)), _GRADIENT_EPSILON)
    error = max(_face_error(field, 0), _face_error(field, 1), _face_error(field, 2)) / scale
    return DiagnosticCheck("Periodic", f"err={error:.3g}", error <= 0.03)


def _face_error(field: np.ndarray, axis: int) -> float:
    first = np.take(field, 0, axis=axis)
    last = np.take(field, -1, axis=axis)
    return float(np.nanmean(np.abs(first - last)))


def _separation_check(field: np.ndarray) -> DiagnosticCheck:
    positive = float(np.mean(field > 0.0))
    negative = float(np.mean(field < 0.0))
    ok = positive > 0.05 and negative > 0.05
    return DiagnosticCheck("Separation", f"+/-={positive:.2f}/{negative:.2f}", ok)


def _smoothness_check(field: np.ndarray, gradient_norm: np.ndarray) -> DiagnosticCheck:
    sample = _surface_sample(gradient_norm, np.abs(field))
    minimum = float(np.nanmin(sample))
    return DiagnosticCheck("Self-X", f"min|grad|={minimum:.3g}", minimum >= 0.05)


def _singularity_check(field: np.ndarray, gradient_norm: np.ndarray) -> DiagnosticCheck:
    sample = _surface_sample(gradient_norm, np.abs(field))
    risk = float(np.mean(sample < 0.05))
    return DiagnosticCheck("Singular", f"risk={risk:.1%}", risk <= 0.01)


def _error_checks() -> tuple[DiagnosticCheck, ...]:
    titles = ("Surface", "Minimal", "Periodic", "Self-X", "Separation", "Singular")
    return tuple(DiagnosticCheck(title, "error", False) for title in titles)


def _error_text(summary: AdvancedEquationSummary) -> str:
    return "\n".join(["Equation could not be evaluated:", summary.error])


def _wrapped_equation(equation: str) -> list[str]:
    return wrap(f"F(X,Y,Z) = {equation}", width=_WRAP_WIDTH, break_long_words=False)
