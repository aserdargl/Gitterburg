from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Any, Callable

import numpy as np

from services.advanced_porous_field_result import AdvancedPorousBinaryField
from services.advanced_porous_reaction_diffusion_constants import (
    BOUNDARY_KEY,
    CLIP_MAX,
    CLIP_MIN,
    DEFAULT_BOUNDARY,
    DEFAULT_DU,
    DEFAULT_DV,
    DEFAULT_FEED_RATE,
    DEFAULT_INITIAL_NOISE,
    DEFAULT_ITERATION_COUNT,
    DEFAULT_KILL_RATE,
    DEFAULT_LENGTH,
    DEFAULT_RADIUS,
    DEFAULT_RANDOM_SEED,
    DEFAULT_THRESHOLD,
    DEFAULT_TIME_STEP,
    DU_KEY,
    DV_KEY,
    FEED_RATE_KEY,
    FIELD_PROFILE_KEY,
    FINAL_U_WEIGHT,
    FULL_SEED_SCALE,
    HEIGHT_KEY,
    INITIAL_NOISE_KEY,
    ITERATION_COUNT_KEY,
    KILL_RATE_KEY,
    LAPLACIAN_CENTER_WEIGHT,
    LENGTH_KEY,
    MIN_ITERATIONS,
    MIN_PATCH_MARGIN,
    MIN_SEED_COUNT,
    ONE_THIRD_POWER,
    PATCH_SPAN_DIVISOR,
    PREVIEW_ITERATION_DIVISOR,
    PREVIEW_MIN_ITERATIONS,
    PREVIEW_SEED_SCALE,
    PREVIEW_STEP_DIVISOR,
    RADIUS_KEY,
    RANDOM_SEED_KEY,
    RD_FINAL_LABEL,
    RD_PREVIEW_LABEL,
    THRESHOLD_KEY,
    TIME_STEP_KEY,
    TOTAL_PROFILE_KEY,
    U_PATCH_BASE,
    U_PATCH_VARIATION,
    UNITY_VALUE,
    V_PATCH_BASE,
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
class ReactionDiffusionDependencies:
    """Injected helpers for reaction-diffusion field generation."""

    scaled_shape: ShapeResolver
    real_coordinate_grids: GridBuilder
    boundary_mask: BoundaryMaskBuilder
    normalize_field: NormalizeField
    binary_from_threshold: ThresholdBinaryBuilder


@dataclass(frozen=True)
class _ReactionParameters:
    rng: np.random.Generator
    noise: float
    du: float
    dv: float
    feed: float
    kill: float
    time_step: float
    iterations: int
    threshold: float


@dataclass(frozen=True)
class _ReactionGeometry:
    shape: tuple[int, int, int]
    mask: np.ndarray


@dataclass
class _ReactionState:
    u: np.ndarray
    v: np.ndarray


def generate_reaction_diffusion_field(
    values: dict[str, Any],
    preview: bool,
    base_resolution: int,
    dependencies: ReactionDiffusionDependencies,
) -> AdvancedPorousBinaryField:
    """Generate the reaction-diffusion binary and visualization fields."""
    started_at = perf_counter()
    parameters = _reaction_parameters(values, preview)
    geometry = _reaction_geometry(values, base_resolution, dependencies)
    state = _initial_state(geometry.shape, parameters)
    _seed_reaction_patches(state, parameters, preview)
    preview_field = _simulate_reaction(state, parameters)
    return _result_payload(state, geometry, parameters, preview, preview_field, dependencies, started_at)


def _reaction_parameters(values: dict[str, Any], preview: bool) -> _ReactionParameters:
    iterations = _iteration_count(values, preview)
    return _ReactionParameters(
        rng=np.random.default_rng(int(values.get(RANDOM_SEED_KEY, DEFAULT_RANDOM_SEED))),
        noise=float(values.get(INITIAL_NOISE_KEY, DEFAULT_INITIAL_NOISE)),
        du=float(values.get(DU_KEY, DEFAULT_DU)),
        dv=float(values.get(DV_KEY, DEFAULT_DV)),
        feed=float(values.get(FEED_RATE_KEY, DEFAULT_FEED_RATE)),
        kill=float(values.get(KILL_RATE_KEY, DEFAULT_KILL_RATE)),
        time_step=float(values.get(TIME_STEP_KEY, DEFAULT_TIME_STEP)),
        iterations=iterations,
        threshold=float(values.get(THRESHOLD_KEY, DEFAULT_THRESHOLD)),
    )


def _iteration_count(values: dict[str, Any], preview: bool) -> int:
    iterations = int(max(MIN_ITERATIONS, round(values.get(ITERATION_COUNT_KEY, DEFAULT_ITERATION_COUNT))))
    if preview:
        return max(PREVIEW_MIN_ITERATIONS, iterations // PREVIEW_ITERATION_DIVISOR)
    return iterations


def _reaction_geometry(
    values: dict[str, Any],
    base_resolution: int,
    dependencies: ReactionDiffusionDependencies,
) -> _ReactionGeometry:
    lengths = _lengths(values)
    shape = dependencies.scaled_shape(lengths, base_resolution)
    coordinates = dependencies.real_coordinate_grids(shape, lengths)
    return _ReactionGeometry(shape, _reaction_boundary_mask(values, lengths, coordinates, dependencies))


def _reaction_boundary_mask(
    values: dict[str, Any],
    lengths: tuple[float, float, float],
    coordinates: tuple[np.ndarray, np.ndarray, np.ndarray],
    dependencies: ReactionDiffusionDependencies,
) -> np.ndarray:
    return dependencies.boundary_mask(
        coordinates[0],
        coordinates[1],
        coordinates[2],
        lengths,
        str(values.get(BOUNDARY_KEY, DEFAULT_BOUNDARY)),
        float(values.get(RADIUS_KEY, DEFAULT_RADIUS)),
    )


def _lengths(values: dict[str, Any]) -> tuple[float, float, float]:
    return (
        float(values.get(LENGTH_KEY, DEFAULT_LENGTH)),
        float(values.get(WIDTH_KEY, DEFAULT_LENGTH)),
        float(values.get(HEIGHT_KEY, DEFAULT_LENGTH)),
    )


def _initial_state(shape: tuple[int, int, int], parameters: _ReactionParameters) -> _ReactionState:
    u = np.ones(shape, dtype=np.float32)
    v = np.zeros(shape, dtype=np.float32)
    u += parameters.noise * parameters.rng.standard_normal(shape, dtype=np.float32)
    return _ReactionState(u, v)


def _seed_reaction_patches(state: _ReactionState, parameters: _ReactionParameters, preview: bool) -> None:
    seed_count = _seed_count(state.u.shape, preview)
    spans = _patch_spans(state.u.shape)
    margins = _patch_margins(spans)
    for _ in range(seed_count):
        _apply_seed_patch(state, parameters, spans, margins)


def _seed_count(shape: tuple[int, int, int], preview: bool) -> int:
    scale = PREVIEW_SEED_SCALE if preview else FULL_SEED_SCALE
    volume_side = (shape[0] * shape[1] * shape[2]) ** ONE_THIRD_POWER
    return max(MIN_SEED_COUNT, int(round(volume_side * scale)))


def _patch_spans(shape: tuple[int, int, int]) -> tuple[int, int, int]:
    return (
        max(1, shape[0] // PATCH_SPAN_DIVISOR),
        max(1, shape[1] // PATCH_SPAN_DIVISOR),
        max(1, shape[2] // PATCH_SPAN_DIVISOR),
    )


def _patch_margins(spans: tuple[int, int, int]) -> tuple[int, int, int]:
    return (
        max(spans[0] + 1, MIN_PATCH_MARGIN),
        max(spans[1] + 1, MIN_PATCH_MARGIN),
        max(spans[2] + 1, MIN_PATCH_MARGIN),
    )


def _apply_seed_patch(
    state: _ReactionState,
    parameters: _ReactionParameters,
    spans: tuple[int, int, int],
    margins: tuple[int, int, int],
) -> None:
    patch = _patch_slices(state.u.shape, parameters, spans, margins)
    local_shape = state.v[patch].shape
    state.v[patch] = np.maximum(state.v[patch], _v_seed_values(parameters, local_shape))
    state.u[patch] = np.minimum(state.u[patch], _u_seed_values(parameters, local_shape))


def _patch_slices(
    shape: tuple[int, int, int],
    parameters: _ReactionParameters,
    spans: tuple[int, int, int],
    margins: tuple[int, int, int],
) -> tuple[slice, slice, slice]:
    centers = _patch_centers(shape, parameters, margins)
    radii = _patch_radii(parameters, spans)
    return (
        _axis_slice(centers[0], radii[0], shape[0]),
        _axis_slice(centers[1], radii[1], shape[1]),
        _axis_slice(centers[2], radii[2], shape[2]),
    )


def _patch_centers(
    shape: tuple[int, int, int],
    parameters: _ReactionParameters,
    margins: tuple[int, int, int],
) -> tuple[int, int, int]:
    return (
        _random_center(parameters.rng, margins[0], shape[0]),
        _random_center(parameters.rng, margins[1], shape[1]),
        _random_center(parameters.rng, margins[2], shape[2]),
    )


def _random_center(rng: np.random.Generator, margin: int, dimension: int) -> int:
    return int(rng.integers(margin, max(margin + 1, dimension - margin)))


def _patch_radii(parameters: _ReactionParameters, spans: tuple[int, int, int]) -> tuple[int, int, int]:
    return (
        int(parameters.rng.integers(1, spans[0] + 1)),
        int(parameters.rng.integers(1, spans[1] + 1)),
        int(parameters.rng.integers(1, spans[2] + 1)),
    )


def _axis_slice(center: int, radius: int, dimension: int) -> slice:
    return slice(max(center - radius, 0), min(center + radius + 1, dimension))


def _v_seed_values(parameters: _ReactionParameters, shape: tuple[int, ...]) -> np.ndarray:
    return V_PATCH_BASE + parameters.noise * parameters.rng.random(shape, dtype=np.float32)


def _u_seed_values(parameters: _ReactionParameters, shape: tuple[int, ...]) -> np.ndarray:
    return U_PATCH_BASE + U_PATCH_VARIATION * parameters.rng.random(shape, dtype=np.float32)


def _simulate_reaction(state: _ReactionState, parameters: _ReactionParameters) -> np.ndarray | None:
    preview_field = None
    preview_step = max(MIN_ITERATIONS, parameters.iterations // PREVIEW_STEP_DIVISOR)
    for step in range(parameters.iterations):
        _advance_state(state, parameters)
        if step == preview_step:
            preview_field = state.v.copy()
    return preview_field


def _advance_state(state: _ReactionState, parameters: _ReactionParameters) -> None:
    lap_u = _laplacian(state.u)
    lap_v = _laplacian(state.v)
    uvv = state.u * state.v * state.v
    state.u += (parameters.du * lap_u - uvv + parameters.feed * (UNITY_VALUE - state.u)) * parameters.time_step
    state.v += (parameters.dv * lap_v + uvv - (parameters.feed + parameters.kill) * state.v) * parameters.time_step
    np.clip(state.u, CLIP_MIN, CLIP_MAX, out=state.u)
    np.clip(state.v, CLIP_MIN, CLIP_MAX, out=state.v)


def _laplacian(field: np.ndarray) -> np.ndarray:
    return (
        np.roll(field, 1, 0) + np.roll(field, -1, 0)
        + np.roll(field, 1, 1) + np.roll(field, -1, 1)
        + np.roll(field, 1, 2) + np.roll(field, -1, 2)
        - LAPLACIAN_CENTER_WEIGHT * field
    )


def _result_payload(
    state: _ReactionState,
    geometry: _ReactionGeometry,
    parameters: _ReactionParameters,
    preview: bool,
    preview_field: np.ndarray | None,
    dependencies: ReactionDiffusionDependencies,
    started_at: float,
) -> AdvancedPorousBinaryField:
    field = dependencies.normalize_field(state.v - FINAL_U_WEIGHT * state.u)
    binary = dependencies.binary_from_threshold(field, geometry.mask, parameters.threshold)
    visual = _visualization_field(field, preview_field, preview, dependencies)
    elapsed = perf_counter() - started_at
    return AdvancedPorousBinaryField(binary, visual, _visualization_label(preview), _description(parameters), _profile(elapsed))


def _visualization_field(
    field: np.ndarray,
    preview_field: np.ndarray | None,
    preview: bool,
    dependencies: ReactionDiffusionDependencies,
) -> np.ndarray:
    selected = preview_field if preview and preview_field is not None else field
    return dependencies.normalize_field(selected)


def _visualization_label(preview: bool) -> str:
    return RD_PREVIEW_LABEL if preview else RD_FINAL_LABEL


def _description(parameters: _ReactionParameters) -> str:
    return f"Gray-Scott 3D prototype generated | iter={parameters.iterations} | threshold={parameters.threshold:.3f}"


def _profile(elapsed: float) -> dict[str, float]:
    return {FIELD_PROFILE_KEY: elapsed, TOTAL_PROFILE_KEY: elapsed}
