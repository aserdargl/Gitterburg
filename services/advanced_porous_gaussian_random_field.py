from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

import numpy as np

from services.advanced_porous_field_result import AdvancedPorousBinaryField
from services.advanced_porous_gaussian_random_field_constants import (
    BOUNDARY_KEY,
    CORRELATION_LENGTH_KEY,
    DEFAULT_BOUNDARY,
    DEFAULT_CORRELATION_LENGTH,
    DEFAULT_LENGTH,
    DEFAULT_RADIUS,
    DEFAULT_RANDOM_SEED,
    DEFAULT_THRESHOLD,
    FIELD_LABEL,
    FIELD_PROFILE_KEY,
    FILTER_MODE,
    HEIGHT_KEY,
    LENGTH_KEY,
    MIN_CORRELATION_LENGTH,
    PROFILE_ZERO,
    PROTOTYPE_DESCRIPTION,
    RADIUS_KEY,
    RANDOM_SEED_KEY,
    THRESHOLD_KEY,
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
SmoothField = Callable[[np.ndarray, float, str], np.ndarray]


@dataclass(frozen=True)
class GaussianRandomFieldDependencies:
    """Injected helpers for Gaussian random-field generation."""

    scaled_shape: ShapeResolver
    real_coordinate_grids: GridBuilder
    boundary_mask: BoundaryMaskBuilder
    normalize_field: NormalizeField
    binary_from_threshold: ThresholdBinaryBuilder
    smooth_field: SmoothField


def generate_gaussian_random_field(
    values: dict[str, Any],
    base_resolution: int,
    dependencies: GaussianRandomFieldDependencies,
) -> AdvancedPorousBinaryField:
    """Generate the Gaussian random-field binary and visualization fields."""
    lengths = _lengths(values)
    shape = dependencies.scaled_shape(lengths, base_resolution)
    mask = _mask(values, lengths, shape, dependencies)
    field = _field(values, shape, dependencies)
    binary = dependencies.binary_from_threshold(field, mask, _threshold(values))
    return AdvancedPorousBinaryField(binary, field, FIELD_LABEL, PROTOTYPE_DESCRIPTION, _profile())


def _lengths(values: dict[str, Any]) -> tuple[float, float, float]:
    return (
        float(values.get(LENGTH_KEY, DEFAULT_LENGTH)),
        float(values.get(WIDTH_KEY, DEFAULT_LENGTH)),
        float(values.get(HEIGHT_KEY, DEFAULT_LENGTH)),
    )


def _mask(
    values: dict[str, Any],
    lengths: tuple[float, float, float],
    shape: tuple[int, int, int],
    dependencies: GaussianRandomFieldDependencies,
) -> np.ndarray:
    coordinates = dependencies.real_coordinate_grids(shape, lengths)
    boundary, radius = _boundary_settings(values)
    return dependencies.boundary_mask(coordinates[0], coordinates[1], coordinates[2], lengths, boundary, radius)


def _boundary_settings(values: dict[str, Any]) -> tuple[str, float]:
    return str(values.get(BOUNDARY_KEY, DEFAULT_BOUNDARY)), float(values.get(RADIUS_KEY, DEFAULT_RADIUS))


def _field(
    values: dict[str, Any],
    shape: tuple[int, int, int],
    dependencies: GaussianRandomFieldDependencies,
) -> np.ndarray:
    rng = np.random.default_rng(int(values.get(RANDOM_SEED_KEY, DEFAULT_RANDOM_SEED)))
    field = rng.standard_normal(shape, dtype=np.float32)
    smoothed = dependencies.smooth_field(field, _correlation_length(values), FILTER_MODE)
    return dependencies.normalize_field(smoothed)


def _correlation_length(values: dict[str, Any]) -> float:
    return max(float(values.get(CORRELATION_LENGTH_KEY, DEFAULT_CORRELATION_LENGTH)), MIN_CORRELATION_LENGTH)


def _threshold(values: dict[str, Any]) -> float:
    return float(values.get(THRESHOLD_KEY, DEFAULT_THRESHOLD))


def _profile() -> dict[str, float]:
    return {FIELD_PROFILE_KEY: PROFILE_ZERO, TOTAL_PROFILE_KEY: PROFILE_ZERO}

