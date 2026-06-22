from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Any, Callable

import numpy as np

from services.advanced_porous_field_result import AdvancedPorousBinaryField
from services.advanced_porous_spinodal_constants import (
    BOUNDARY_KEY,
    CLIP_MAX,
    CLIP_MIN,
    DEFAULT_BOUNDARY,
    DEFAULT_EPSILON,
    DEFAULT_INITIAL_NOISE,
    DEFAULT_ITERATION_COUNT,
    DEFAULT_LENGTH,
    DEFAULT_MOBILITY,
    DEFAULT_RADIUS,
    DEFAULT_RANDOM_SEED,
    DEFAULT_THRESHOLD,
    DEFAULT_TIME_STEP,
    EPSILON_KEY,
    FIELD_LABEL,
    FIELD_PROFILE_KEY,
    HEIGHT_KEY,
    INITIAL_NOISE_KEY,
    ITERATION_COUNT_KEY,
    LAPLACIAN_CENTER_WEIGHT,
    LENGTH_KEY,
    MIN_ITERATIONS,
    MOBILITY_KEY,
    PREVIEW_ITERATION_DIVISOR,
    PREVIEW_MIN_ITERATIONS,
    PREVIEW_STEP_DIVISOR,
    RADIUS_KEY,
    RANDOM_SEED_KEY,
    THRESHOLD_KEY,
    TIME_STEP_KEY,
    TOTAL_PROFILE_KEY,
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
NormalizeField = Callable[[np.ndarray], np.ndarray]
ThresholdBinaryBuilder = Callable[[np.ndarray, np.ndarray, float], np.ndarray]


@dataclass(frozen=True)
class SpinodalDependencies:
    """Injected helpers for Spinodal / Cahn-Hilliard field generation."""

    scaled_shape: ShapeResolver
    real_coordinate_grids: GridBuilder
    boundary_mask: BoundaryMaskBuilder
    normalize_field: NormalizeField
    binary_from_threshold: ThresholdBinaryBuilder


@dataclass(frozen=True)
class _SpinodalSettings:
    rng: np.random.Generator
    initial_noise: float
    mobility: float
    epsilon: float
    time_step: float
    iterations: int
    threshold: float


@dataclass(frozen=True)
class _SpinodalGeometry:
    shape: tuple[int, int, int]
    mask: np.ndarray


def generate_spinodal_cahn_hilliard_field(
    values: dict[str, Any],
    preview: bool,
    base_resolution: int,
    dependencies: SpinodalDependencies,
) -> AdvancedPorousBinaryField:
    """Generate the Spinodal / Cahn-Hilliard binary and visualization fields."""
    started_at = perf_counter()
    settings = _settings(values, preview)
    geometry = _geometry(values, base_resolution, dependencies)
    phi = _initial_phi(geometry.shape, settings)
    preview_field = _simulate(phi, settings)
    binary, visual = _binary_visual_fields(phi, preview_field, preview, settings, geometry, dependencies)
    return _result(binary, visual, settings.iterations, started_at)


def _settings(values: dict[str, Any], preview: bool) -> _SpinodalSettings:
    return _SpinodalSettings(
        rng=np.random.default_rng(int(values.get(RANDOM_SEED_KEY, DEFAULT_RANDOM_SEED))),
        initial_noise=float(values.get(INITIAL_NOISE_KEY, DEFAULT_INITIAL_NOISE)),
        mobility=float(values.get(MOBILITY_KEY, DEFAULT_MOBILITY)),
        epsilon=float(values.get(EPSILON_KEY, DEFAULT_EPSILON)),
        time_step=float(values.get(TIME_STEP_KEY, DEFAULT_TIME_STEP)),
        iterations=_iterations(values, preview),
        threshold=float(values.get(THRESHOLD_KEY, DEFAULT_THRESHOLD)),
    )


def _iterations(values: dict[str, Any], preview: bool) -> int:
    iterations = int(max(MIN_ITERATIONS, round(values.get(ITERATION_COUNT_KEY, DEFAULT_ITERATION_COUNT))))
    if preview:
        return max(PREVIEW_MIN_ITERATIONS, iterations // PREVIEW_ITERATION_DIVISOR)
    return iterations


def _geometry(
    values: dict[str, Any],
    base_resolution: int,
    dependencies: SpinodalDependencies,
) -> _SpinodalGeometry:
    lengths = _lengths(values)
    shape = dependencies.scaled_shape(lengths, base_resolution)
    coordinates = dependencies.real_coordinate_grids(shape, lengths)
    mask = _boundary_mask(values, lengths, coordinates, dependencies)
    return _SpinodalGeometry(shape, mask)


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
    return settings.initial_noise * settings.rng.standard_normal(shape, dtype=np.float32)


def _simulate(phi: np.ndarray, settings: _SpinodalSettings) -> np.ndarray | None:
    preview_field = None
    preview_step = max(1, settings.iterations // PREVIEW_STEP_DIVISOR)
    for step in range(settings.iterations):
        _advance(phi, settings)
        if step == preview_step:
            preview_field = phi.copy()
    return preview_field


def _binary_visual_fields(
    phi: np.ndarray,
    preview_field: np.ndarray | None,
    preview: bool,
    settings: _SpinodalSettings,
    geometry: _SpinodalGeometry,
    dependencies: SpinodalDependencies,
) -> tuple[np.ndarray, np.ndarray]:
    final_field = dependencies.normalize_field(phi)
    binary = dependencies.binary_from_threshold(final_field, geometry.mask, settings.threshold)
    visual = _visualization_field(final_field, preview_field, preview, dependencies)
    return binary, visual


def _advance(phi: np.ndarray, settings: _SpinodalSettings) -> None:
    chemical_potential = phi ** 3 - phi - (settings.epsilon ** 2) * _laplacian(phi)
    phi += settings.time_step * settings.mobility * _laplacian(chemical_potential)
    np.clip(phi, CLIP_MIN, CLIP_MAX, out=phi)


def _laplacian(field: np.ndarray) -> np.ndarray:
    return (
        np.roll(field, 1, 0) + np.roll(field, -1, 0)
        + np.roll(field, 1, 1) + np.roll(field, -1, 1)
        + np.roll(field, 1, 2) + np.roll(field, -1, 2)
        - LAPLACIAN_CENTER_WEIGHT * field
    )


def _visualization_field(
    final_field: np.ndarray,
    preview_field: np.ndarray | None,
    preview: bool,
    dependencies: SpinodalDependencies,
) -> np.ndarray:
    selected = preview_field if preview and preview_field is not None else final_field
    return dependencies.normalize_field(selected)


def _result(
    binary: np.ndarray,
    visualization_field: np.ndarray,
    iterations: int,
    started_at: float,
) -> AdvancedPorousBinaryField:
    elapsed = perf_counter() - started_at
    return AdvancedPorousBinaryField(binary, visualization_field, FIELD_LABEL, _description(iterations), _profile(elapsed))


def _description(iterations: int) -> str:
    return f"Spinodal / Cahn-Hilliard prototype | iter={iterations}"


def _profile(elapsed: float) -> dict[str, float]:
    return {FIELD_PROFILE_KEY: elapsed, TOTAL_PROFILE_KEY: elapsed}
