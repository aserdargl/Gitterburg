from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Any, Callable

import numpy as np

from services.advanced_porous_field_result import AdvancedPorousBinaryField
from services.advanced_porous_spinodal_constants import (
    BOUNDARY_KEY,
    DEFAULT_BOUNDARY,
    DEFAULT_DENSITY_PERCENT,
    DEFAULT_EPSILON,
    DEFAULT_INITIAL_NOISE,
    DEFAULT_ITERATION_COUNT,
    DEFAULT_LENGTH,
    DEFAULT_MOBILITY,
    DEFAULT_RADIUS,
    DEFAULT_RANDOM_SEED,
    DEFAULT_TIME_STEP,
    DENSITY_KEY,
    EPSILON_KEY,
    FIELD_LABEL,
    FIELD_PROFILE_KEY,
    HEIGHT_KEY,
    INITIAL_NOISE_KEY,
    ITERATION_COUNT_KEY,
    LENGTH_KEY,
    MIN_ITERATIONS,
    MOBILITY_KEY,
    PREVIEW_STEP_DIVISOR,
    PREVIEW_ITERATION_DIVISOR,
    RADIUS_KEY,
    RANDOM_SEED_KEY,
    SPECTRAL_STABILIZATION,
    TIME_STEP_KEY,
    TOTAL_PROFILE_KEY,
    WIDTH_KEY,
)
from services.advanced_porous_spinodal_solver import (
    CahnHilliardSolverSettings,
)
from services.cahn_hilliard_compute_service import (
    DEFAULT_CAHN_HILLIARD_COMPUTE_SERVICE,
)
from services.cahn_hilliard_compute_request import (
    CahnHilliardComputeRequest,
)
from services.compute_backend_constants import (
    COMPUTE_BACKEND_AUTO,
    COMPUTE_BACKEND_PREFERENCE_KEY,
)

ShapeResolver = Callable[[tuple[float, float, float], int], tuple[int, int, int]]
GridBuilder = Callable[
    [tuple[int, int, int], tuple[float, float, float]],
    tuple[np.ndarray, np.ndarray, np.ndarray],
]
BoundaryMaskBuilder = Callable[
    [np.ndarray, np.ndarray, np.ndarray, tuple[float, float, float], str, float],
    np.ndarray,
]
VolumeFractionBinaryBuilder = Callable[[np.ndarray, np.ndarray, float], tuple[np.ndarray, float]]


@dataclass(frozen=True)
class SpinodalDependencies:
    """Injected helpers for Spinodal / Cahn-Hilliard field generation."""

    scaled_shape: ShapeResolver
    real_coordinate_grids: GridBuilder
    boundary_mask: BoundaryMaskBuilder
    binary_from_volume_fraction: VolumeFractionBinaryBuilder


@dataclass(frozen=True)
class _SpinodalSettings:
    rng: np.random.Generator
    initial_noise: float
    mobility: float
    epsilon: float
    time_step: float
    iterations: int
    density_fraction: float


@dataclass(frozen=True)
class _SpinodalGeometry:
    shape: tuple[int, int, int]
    lengths: tuple[float, float, float]
    mask: np.ndarray


def generate_spinodal_cahn_hilliard_field(
    values: dict[str, Any],
    preview: bool,
    base_resolution: int,
    dependencies: SpinodalDependencies,
    progress_callback: Callable[[int, int], None] | None = None,
    cancellation_probe: Callable[[], None] | None = None,
) -> AdvancedPorousBinaryField:
    """Generate the Spinodal / Cahn-Hilliard binary and visualization fields."""
    started_at = perf_counter()
    settings = _settings(values, preview)
    geometry = _geometry(values, base_resolution, dependencies)
    initial_field = _initial_phi(geometry.shape, settings)
    phi, preview_field, backend = _simulate(
        initial_field, settings, geometry, values,
        progress_callback, cancellation_probe,
    )
    binary, visual = _binary_visual_fields(phi, preview_field, preview, settings, geometry, dependencies)
    return _result(
        binary, visual, settings.iterations, started_at, backend,
    )


def _settings(values: dict[str, Any], preview: bool) -> _SpinodalSettings:
    return _SpinodalSettings(
        rng=np.random.default_rng(int(values.get(RANDOM_SEED_KEY, DEFAULT_RANDOM_SEED))),
        initial_noise=float(values.get(INITIAL_NOISE_KEY, DEFAULT_INITIAL_NOISE)),
        mobility=float(values.get(MOBILITY_KEY, DEFAULT_MOBILITY)),
        epsilon=float(values.get(EPSILON_KEY, DEFAULT_EPSILON)),
        time_step=float(values.get(TIME_STEP_KEY, DEFAULT_TIME_STEP)),
        iterations=_iterations(values, preview),
        density_fraction=float(values.get(DENSITY_KEY, DEFAULT_DENSITY_PERCENT)) / 100.0,
    )


def _iterations(values: dict[str, Any], preview: bool) -> int:
    full_iterations = int(max(MIN_ITERATIONS, round(values.get(ITERATION_COUNT_KEY, DEFAULT_ITERATION_COUNT))))
    if not preview:
        return full_iterations
    return max(MIN_ITERATIONS, full_iterations // PREVIEW_ITERATION_DIVISOR)


def _geometry(
    values: dict[str, Any],
    base_resolution: int,
    dependencies: SpinodalDependencies,
) -> _SpinodalGeometry:
    lengths = _lengths(values)
    shape = dependencies.scaled_shape(lengths, base_resolution)
    coordinates = dependencies.real_coordinate_grids(shape, lengths)
    mask = _boundary_mask(values, lengths, coordinates, dependencies)
    return _SpinodalGeometry(shape, lengths, mask)


def _lengths(values: dict[str, Any]) -> tuple[float, float, float]:
    return (
        float(values.get(LENGTH_KEY, DEFAULT_LENGTH)),
        float(values.get(WIDTH_KEY, DEFAULT_LENGTH)),
        float(values.get(HEIGHT_KEY, DEFAULT_LENGTH)),
    )


def _boundary_mask(
    values: dict[str, Any],
    lengths: tuple[float, float, float],
    coordinates: tuple[np.ndarray, np.ndarray, np.ndarray],
    dependencies: SpinodalDependencies,
) -> np.ndarray:
    boundary, radius = _boundary_settings(values)
    return dependencies.boundary_mask(coordinates[0], coordinates[1], coordinates[2], lengths, boundary, radius)


def _boundary_settings(values: dict[str, Any]) -> tuple[str, float]:
    return str(values.get(BOUNDARY_KEY, DEFAULT_BOUNDARY)), float(values.get(RADIUS_KEY, DEFAULT_RADIUS))


def _initial_phi(shape: tuple[int, int, int], settings: _SpinodalSettings) -> np.ndarray:
    field = settings.initial_noise * settings.rng.standard_normal(shape)
    phase_mean = 2.0 * settings.density_fraction - 1.0
    return field - float(np.mean(field)) + phase_mean


def _simulate(
    phi: np.ndarray,
    settings: _SpinodalSettings,
    geometry: _SpinodalGeometry,
    values: dict[str, Any],
    progress_callback: Callable[[int, int], None] | None,
    cancellation_probe: Callable[[], None] | None,
) -> tuple[np.ndarray, np.ndarray | None, str]:
    solver_settings = _solver_settings(settings)
    snapshot_step = max(1, settings.iterations // PREVIEW_STEP_DIVISOR)
    computational_lengths = tuple(float(size) for size in geometry.shape)
    request = CahnHilliardComputeRequest(
        phi, computational_lengths, solver_settings, settings.iterations,
        snapshot_step,
        str(values.get(COMPUTE_BACKEND_PREFERENCE_KEY, COMPUTE_BACKEND_AUTO)),
        progress_callback, cancellation_probe,
    )
    result = DEFAULT_CAHN_HILLIARD_COMPUTE_SERVICE.simulate(request)
    return result.field, result.snapshot, result.backend


def _solver_settings(settings: _SpinodalSettings) -> CahnHilliardSolverSettings:
    return CahnHilliardSolverSettings(
        settings.mobility,
        settings.epsilon,
        settings.time_step,
        SPECTRAL_STABILIZATION,
    )


def _binary_visual_fields(
    phi: np.ndarray,
    preview_field: np.ndarray | None,
    preview: bool,
    settings: _SpinodalSettings,
    geometry: _SpinodalGeometry,
    dependencies: SpinodalDependencies,
) -> tuple[np.ndarray, np.ndarray]:
    binary, _threshold = dependencies.binary_from_volume_fraction(phi, geometry.mask, settings.density_fraction)
    visual = _visualization_field(phi, preview_field, preview)
    return binary, visual


def _visualization_field(
    final_field: np.ndarray,
    preview_field: np.ndarray | None,
    preview: bool,
) -> np.ndarray:
    selected = preview_field if preview and preview_field is not None else final_field
    return np.asarray(selected, dtype=np.float32).copy()


def _result(
    binary: np.ndarray,
    visualization_field: np.ndarray,
    iterations: int,
    started_at: float,
    backend: str,
) -> AdvancedPorousBinaryField:
    elapsed = perf_counter() - started_at
    return AdvancedPorousBinaryField(
        binary, visualization_field, FIELD_LABEL,
        _description(iterations, backend), _profile(elapsed),
    )


def _description(iterations: int, backend: str) -> str:
    return (
        f"Mass-conserving periodic Cahn-Hilliard | "
        f"iter={iterations} | {backend}"
    )


def _profile(elapsed: float) -> dict[str, float]:
    return {FIELD_PROFILE_KEY: elapsed, TOTAL_PROFILE_KEY: elapsed}
