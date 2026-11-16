from __future__ import annotations

from collections.abc import Callable

import numpy as np

from services.weierstrass_repetition import repeated_surface_points


WEIERSTRASS_PARAMETRIC_MODE = "Weierstrass Parametric"
WEIERSTRASS_IMPLICIT_MODE = "Weierstrass Implicit"
WEIERSTRASS_SURFACES = ("Enneper", "Catenoid", "Helicoid")
DEFAULT_WEIERSTRASS_SURFACE = WEIERSTRASS_SURFACES[0]
DEFAULT_PARAMETER_MIN = -1.5
DEFAULT_PARAMETER_MAX = 1.5
DEFAULT_PARAMETER_SAMPLES = 48

WEIERSTRASS_IMPLICIT_EQUATIONS = {
    "Enneper": "729*X**6 - 2187*X**4*Y**2 + 1215*X**4*Z**3 + 4374*X**4*Z**2 - 729*X**4*Z + 2187*X**2*Y**4 + 6318*X**2*Y**2*Z**3 + 1458*X**2*Y**2*Z + 432*X**2*Z**6 + 3888*X**2*Z**5 + 6480*X**2*Z**4 - 3888*X**2*Z**3 - 729*Y**6 + 1215*Y**4*Z**3 - 4374*Y**4*Z**2 - 729*Y**4*Z - 432*Y**2*Z**6 + 3888*Y**2*Z**5 - 6480*Y**2*Z**4 - 3888*Y**2*Z**3 - 64*Z**9 + 1152*Z**7 - 5184*Z**5",
    "Catenoid": "sqrt(X**2+Y**2) - a*cosh(Z/a)",
    "Helicoid": "X*sin(Z/a) - Y*cos(Z/a)",
}


def implicit_equation(surface_name: str) -> str:
    """Return the editable implicit equation for a Weierstrass surface."""
    return WEIERSTRASS_IMPLICIT_EQUATIONS.get(surface_name, WEIERSTRASS_IMPLICIT_EQUATIONS[DEFAULT_WEIERSTRASS_SURFACE])


def scaled_implicit_equation(surface_name: str, scale: float) -> str:
    """Return F(X,Y,Z)=0 for the uniformly scaled parametric surface."""
    safe_scale = max(float(scale), 1e-6)
    equation = implicit_equation(surface_name).replace("a", "1")
    substitutions = {
        "X": f"(X/{safe_scale:g})",
        "Y": f"(Y/{safe_scale:g})",
        "Z": f"(Z/{safe_scale:g})",
    }
    for variable, replacement in substitutions.items():
        equation = equation.replace(variable, replacement)
    return f"F(X,Y,Z) = {equation} = 0"


def parametric_distance_field(
    surface_name: str,
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
    parameter_min: float,
    parameter_max: float,
    parameter_samples: int,
    scale: float,
    repeat_counts: tuple[int, int, int] = (1, 1, 1),
) -> np.ndarray:
    """Approximate distance from a Cartesian grid to a sampled minimal surface."""
    from scipy.spatial import cKDTree

    points = sample_parametric_surface(surface_name, parameter_min, parameter_max, parameter_samples, scale)
    from core.tiled_generation_context import tiled_generation_state
    from types import SimpleNamespace

    tiled = tiled_generation_state()
    bounds = tuple((float(np.min(grid)), float(np.max(grid))) if tiled is None else
                   tiled.axis_bounds(SimpleNamespace(key=f"parametric_{axis}",coordinate=grid))
                   for axis,grid in enumerate((x_grid,y_grid,z_grid)))
    points = repeated_surface_points(points, bounds, repeat_counts)
    queries = np.column_stack((x_grid.ravel(), y_grid.ravel(), z_grid.ravel()))
    distances, _indices = cKDTree(points).query(queries, workers=-1)
    return distances.reshape(x_grid.shape).astype(np.float32)


def sample_parametric_surface(
    surface_name: str,
    parameter_min: float,
    parameter_max: float,
    parameter_samples: int,
    scale: float,
) -> np.ndarray:
    """Return sampled XYZ points for a supported Weierstrass minimal surface."""
    samples = max(int(parameter_samples), 8)
    parameter = np.linspace(parameter_min, parameter_max, samples)
    u_grid, v_grid = np.meshgrid(parameter, parameter, indexing="ij")
    surface = _PARAMETRIC_SURFACES.get(surface_name, _PARAMETRIC_SURFACES[DEFAULT_WEIERSTRASS_SURFACE])
    x_values, y_values, z_values = surface(u_grid, v_grid)
    points = np.column_stack((x_values.ravel(), y_values.ravel(), z_values.ravel()))
    return np.asarray(points * max(float(scale), 1e-6), dtype=np.float64)


def _enneper(u: np.ndarray, v: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    x_values = u - u**3 / 3.0 + u * v**2
    y_values = v - v**3 / 3.0 + v * u**2
    return x_values, y_values, u**2 - v**2


def _catenoid(u: np.ndarray, v: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    radius = np.cosh(v)
    return radius * np.cos(u), radius * np.sin(u), v


def _helicoid(u: np.ndarray, v: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return v * np.cos(u), v * np.sin(u), u


_PARAMETRIC_SURFACES: dict[str, Callable] = {
    "Enneper": _enneper,
    "Catenoid": _catenoid,
    "Helicoid": _helicoid,
}
