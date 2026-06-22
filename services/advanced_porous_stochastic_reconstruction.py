from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Any, Callable

import numpy as np

from services.advanced_porous_field_result import AdvancedPorousBinaryField
from services.advanced_porous_stochastic_reconstruction_constants import (
    BOUNDARY_KEY,
    DEFAULT_BOUNDARY,
    DEFAULT_ITERATION_COUNT,
    DEFAULT_LENGTH,
    DEFAULT_RADIUS,
    DEFAULT_RANDOM_SEED,
    DEFAULT_TARGET_PORE_SIZE,
    DEFAULT_TARGET_POROSITY,
    FIELD_PROFILE_KEY,
    HEIGHT_KEY,
    ITERATION_COUNT_KEY,
    LENGTH_KEY,
    MIN_BATCH_COUNT,
    MIN_ITERATIONS,
    MIN_PORE_SIZE,
    OBJECTIVE_PORE_WEIGHT,
    POROSITY_MAX_PERCENT,
    POROSITY_MIN_PERCENT,
    PREVIEW_ITERATION_DIVISOR,
    PREVIEW_MIN_ITERATIONS,
    RADIUS_KEY,
    RANDOM_SEED_KEY,
    RECONSTRUCTION_FIELD_LABEL,
    SMOOTHING_MODE,
    SMOOTHING_SIGMA,
    TARGET_PORE_SIZE_KEY,
    TARGET_POROSITY_KEY,
    TOTAL_PROFILE_KEY,
    VOXEL_BATCH_FRACTION,
    WIDTH_KEY,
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
ForceMixedBinary = Callable[[np.ndarray, np.ndarray], np.ndarray]
SmoothField = Callable[[np.ndarray, float, str], np.ndarray]


@dataclass(frozen=True)
class StochasticReconstructionDependencies:
    """Injected helpers for stochastic reconstruction field generation."""

    scaled_shape: ShapeResolver
    real_coordinate_grids: GridBuilder
    boundary_mask: BoundaryMaskBuilder
    force_mixed_binary: ForceMixedBinary
    smooth_field: SmoothField


@dataclass(frozen=True)
class _ReconstructionSettings:
    rng: np.random.Generator
    target_porosity: float
    target_pore_size: float
    iterations: int


@dataclass(frozen=True)
class _ReconstructionGeometry:
    shape: tuple[int, int, int]
    mask: np.ndarray


def generate_stochastic_reconstruction_field(
    values: dict[str, Any],
    preview: bool,
    base_resolution: int,
    dependencies: StochasticReconstructionDependencies,
) -> AdvancedPorousBinaryField:
    """Generate the stochastic reconstruction binary and visualization fields."""
    started_at = perf_counter()
    settings = _settings(values, preview)
    geometry = _geometry(values, base_resolution, dependencies)
    binary, objective = _optimized_binary(settings, geometry)
    binary = _masked_binary(binary, geometry, dependencies)
    field = dependencies.smooth_field(binary.astype(np.float32), SMOOTHING_SIGMA, SMOOTHING_MODE)
    return _result(binary, field, objective, started_at)


def _settings(values: dict[str, Any], preview: bool) -> _ReconstructionSettings:
    return _ReconstructionSettings(
        rng=np.random.default_rng(int(values.get(RANDOM_SEED_KEY, DEFAULT_RANDOM_SEED))),
        target_porosity=_target_porosity(values),
        target_pore_size=float(max(values.get(TARGET_PORE_SIZE_KEY, DEFAULT_TARGET_PORE_SIZE), MIN_PORE_SIZE)),
        iterations=_iterations(values, preview),
    )


def _target_porosity(values: dict[str, Any]) -> float:
    value = float(np.clip(values.get(TARGET_POROSITY_KEY, DEFAULT_TARGET_POROSITY), POROSITY_MIN_PERCENT, POROSITY_MAX_PERCENT))
    return value / 100.0


def _iterations(values: dict[str, Any], preview: bool) -> int:
    iterations = int(max(MIN_ITERATIONS, round(values.get(ITERATION_COUNT_KEY, DEFAULT_ITERATION_COUNT))))
    if preview:
        return max(PREVIEW_MIN_ITERATIONS, iterations // PREVIEW_ITERATION_DIVISOR)
    return iterations


def _geometry(
    values: dict[str, Any],
    base_resolution: int,
    dependencies: StochasticReconstructionDependencies,
) -> _ReconstructionGeometry:
    lengths = _lengths(values)
    shape = dependencies.scaled_shape(lengths, base_resolution)
    coordinates = dependencies.real_coordinate_grids(shape, lengths)
    mask = _boundary_mask(values, lengths, coordinates, dependencies)
    return _ReconstructionGeometry(shape, mask)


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
    dependencies: StochasticReconstructionDependencies,
) -> np.ndarray:
    boundary, radius = _boundary_settings(values)
    return dependencies.boundary_mask(
        coordinates[0],
        coordinates[1],
        coordinates[2],
        lengths,
        boundary,
        radius,
    )


def _boundary_settings(values: dict[str, Any]) -> tuple[str, float]:
    return str(values.get(BOUNDARY_KEY, DEFAULT_BOUNDARY)), float(values.get(RADIUS_KEY, DEFAULT_RADIUS))


def _optimized_binary(
    settings: _ReconstructionSettings,
    geometry: _ReconstructionGeometry,
) -> tuple[np.ndarray, float]:
    binary = settings.rng.random(geometry.shape) >= settings.target_porosity
    best_objective = _objective(binary, settings)
    for _ in range(settings.iterations):
        binary, best_objective = _accepted_proposal(binary, best_objective, settings, geometry.shape)
    return binary, best_objective


def _accepted_proposal(
    binary: np.ndarray,
    best_objective: float,
    settings: _ReconstructionSettings,
    shape: tuple[int, int, int],
) -> tuple[np.ndarray, float]:
    proposal = binary.copy()
    _flip_random_voxels(proposal, settings, shape)
    candidate_objective = _objective(proposal, settings)
    if candidate_objective <= best_objective:
        return proposal, candidate_objective
    return binary, best_objective


def _flip_random_voxels(
    proposal: np.ndarray,
    settings: _ReconstructionSettings,
    shape: tuple[int, int, int],
) -> None:
    indices = _random_indices(settings, shape)
    proposal[indices[:, 0], indices[:, 1], indices[:, 2]] = ~proposal[indices[:, 0], indices[:, 1], indices[:, 2]]


def _random_indices(settings: _ReconstructionSettings, shape: tuple[int, int, int]) -> np.ndarray:
    batch = max(MIN_BATCH_COUNT, int(np.prod(shape) * VOXEL_BATCH_FRACTION))
    return np.column_stack([settings.rng.integers(0, shape[axis], size=batch) for axis in range(3)])


def _objective(binary: np.ndarray, settings: _ReconstructionSettings) -> float:
    porosity_error = abs(_porosity(binary) - settings.target_porosity)
    pore_error = abs(_void_pore_size_proxy(binary) - settings.target_pore_size) / max(settings.target_pore_size, 1.0)
    return porosity_error + OBJECTIVE_PORE_WEIGHT * pore_error


def _porosity(binary: np.ndarray) -> float:
    return 1.0 - float(np.mean(binary))


def _void_pore_size_proxy(binary: np.ndarray) -> float:
    from scipy.ndimage import distance_transform_edt

    void = ~binary
    if not np.any(void):
        return 0.0
    distances = distance_transform_edt(void)
    return float(2.0 * np.mean(distances[void]))


def _masked_binary(
    binary: np.ndarray,
    geometry: _ReconstructionGeometry,
    dependencies: StochasticReconstructionDependencies,
) -> np.ndarray:
    binary &= geometry.mask
    return dependencies.force_mixed_binary(binary, geometry.mask)


def _result(
    binary: np.ndarray,
    visualization_field: np.ndarray,
    objective: float,
    started_at: float,
) -> AdvancedPorousBinaryField:
    elapsed = perf_counter() - started_at
    return AdvancedPorousBinaryField(binary, visualization_field, RECONSTRUCTION_FIELD_LABEL, _description(objective), _profile(elapsed))


def _description(objective: float) -> str:
    return f"Stochastic reconstruction prototype | objective={objective:.4f}"


def _profile(elapsed: float) -> dict[str, float]:
    return {FIELD_PROFILE_KEY: elapsed, TOTAL_PROFILE_KEY: elapsed}
