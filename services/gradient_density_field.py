from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.ndimage import gaussian_filter

from core.rust_backend import RustGridBackend
from services.tpms_morphology import morphology_density_threshold
from services.gradient_spatial_profile import (
    GradientSpatialPoint,
    normalized_profile_coordinates,
    normalized_spatial_points,
    normalized_spatial_profile,
    spatial_profile_axis,
    spatial_profile_enabled,
)


CoordinateBuilder = Callable[
    [str, np.ndarray, np.ndarray, np.ndarray, list[float]],
    dict[str, tuple[str, np.ndarray]],
]
ThresholdResolver = Callable[[float], float]
CoordinateBounds = dict[str, tuple[float, float]]
GRADIENT_AXIS_KEYS = ("x", "y", "z")
DEFAULT_GRADIENT_DENSITY = 30.0
GRADIENT_EPSILON = 1.0e-9
DEFAULT_HELICAL_TURNS = 1.0
DEFAULT_HELICAL_SOFTNESS = 1.1
_RUST_GRADIENT_BACKEND = RustGridBackend()


@dataclass(frozen=True)
class GradientAxis:
    """One active density-gradient axis and its sampled coordinate."""

    key: str
    label: str
    coordinate: np.ndarray
    start_density: float
    end_density: float
    middle_density: float | None = None
    profile: tuple[tuple[float, float], ...] = ()
    spatial_points: tuple[GradientSpatialPoint, ...] = ()
    coordinate_y: np.ndarray | None = None
    coordinate_z: np.ndarray | None = None


@dataclass(frozen=True)
class StreamedGradientThreshold:
    """Global Gradient thresholds and coordinate bounds reused by every slab."""

    density_thresholds: dict[float, float]
    coordinate_bounds: CoordinateBounds
    description: str


@dataclass(frozen=True)
class CartesianGradientParameters:
    """Compact separable inputs for native Cartesian Gradient kernels."""

    normalized_axes: tuple[np.ndarray, np.ndarray, np.ndarray]
    start_thresholds: np.ndarray
    end_thresholds: np.ndarray
    active_axes: np.ndarray
    middle_thresholds: np.ndarray | None = None


def resolve_gradient_axes(
    values: dict[str, Any],
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float],
    coordinate_builder: CoordinateBuilder,
) -> tuple[GradientAxis, ...]:
    """Return active gradient axes using the shared coordinate semantics."""
    coordinates = coordinate_builder(
        str(values.get("gradient_coord_system", "cartesian")),
        real_x, real_y, real_z, lengths,
    )
    coordinates = _with_helical_coordinate(values, coordinates, real_x, real_y, real_z, lengths)
    if spatial_profile_enabled(values):
        if spatial_profile_axis(values) == "xyz":
            points = normalized_spatial_points(values)
            return (GradientAxis(
                "xyz", "XYZ", real_x, points[0].density_percent,
                points[-1].density_percent, spatial_points=points,
                coordinate_y=real_y, coordinate_z=real_z,
            ),)
        return (_profile_axis(values, coordinates),)
    return tuple(_axis(values, coordinates, key) for key in GRADIENT_AXIS_KEYS if _axis_enabled(values, key))


def build_gradient_density_field(
    values: dict[str, Any],
    shape: tuple[int, ...],
    axes: tuple[GradientAxis, ...],
    threshold_resolver: ThresholdResolver,
    bounds: CoordinateBounds | None = None,
) -> tuple[np.ndarray, str]:
    """Build the density-derived threshold field for full or streamed grids."""
    if not axes:
        threshold = threshold_resolver(DEFAULT_GRADIENT_DENSITY)
        return np.full(shape, threshold, dtype=np.float32), "Gradient (no axes)"
    if axes[0].spatial_points:
        return _spatial_threshold_field(axes[0], threshold_resolver), gradient_description(values, axes)
    native = _native_cartesian_field(values, shape, axes, threshold_resolver, bounds)
    if native is not None:
        return native, gradient_description(values, axes)
    field = np.zeros(shape, dtype=np.float32)
    for axis in axes:
        field += _axis_threshold_field(values, axis, threshold_resolver, bounds)
    return field / np.float32(len(axes)), gradient_description(values, axes)


def gradient_density_values(axes: tuple[GradientAxis, ...]) -> tuple[float, ...]:
    """Return unique densities needed to construct the gradient field."""
    if not axes:
        return (DEFAULT_GRADIENT_DENSITY,)
    values = {axis.start_density for axis in axes}
    values.update(axis.end_density for axis in axes)
    values.update(axis.middle_density for axis in axes if axis.middle_density is not None)
    values.update(density for axis in axes for _, density in axis.profile)
    values.update(point.density_percent for axis in axes for point in axis.spatial_points)
    return tuple(sorted(values))


def gradient_coordinate_bounds(axes: tuple[GradientAxis, ...]) -> CoordinateBounds:
    """Return finite coordinate bounds for active axes."""
    return {
        axis.key: _finite_bounds(axis.coordinate)
        for axis in axes
    }


def merge_gradient_coordinate_bounds(
    current: CoordinateBounds,
    update: CoordinateBounds,
) -> CoordinateBounds:
    """Merge slab coordinate bounds into global bounds."""
    result = dict(current)
    for key, (minimum, maximum) in update.items():
        old_minimum, old_maximum = result.get(key, (minimum, maximum))
        result[key] = min(old_minimum, minimum), max(old_maximum, maximum)
    return result


def gradient_description(values: dict[str, Any], axes: tuple[GradientAxis, ...]) -> str:
    """Return the shared Gradient generation description."""
    if not axes:
        return "Gradient (no axes)"
    parts = [
        _axis_description(axis)
        for axis in axes
    ]
    description = ", ".join(parts)
    return _helical_description(values, description)


def create_streamed_gradient_threshold(
    values: dict[str, Any],
    axes: tuple[GradientAxis, ...],
    samples: np.ndarray,
    bounds: CoordinateBounds,
    morphology: str,
    phase: str,
) -> StreamedGradientThreshold:
    """Create the immutable global state used by streamed Gradient slabs."""
    mask = np.ones(samples.shape, dtype=bool)
    thresholds = {
        density: morphology_density_threshold(samples, mask, density, morphology, phase)
        for density in gradient_density_values(axes)
    }
    return StreamedGradientThreshold(thresholds, bounds, gradient_description(values, axes))


def streamed_gradient_field(
    state: StreamedGradientThreshold,
    values: dict[str, Any],
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float],
    coordinate_builder: CoordinateBuilder,
) -> np.ndarray:
    """Build one slab of the globally normalized Gradient threshold field."""
    axes = resolve_gradient_axes(
        values, real_x, real_y, real_z, lengths, coordinate_builder,
    )
    def resolver(density: float) -> float:
        return state.density_thresholds[float(density)]

    field, _ = build_gradient_density_field(
        values, real_x.shape, axes, resolver, state.coordinate_bounds,
    )
    return field


def streamed_cartesian_gradient_parameters(
    state: StreamedGradientThreshold,
    values: dict[str, Any],
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float],
    coordinate_builder: CoordinateBuilder,
) -> CartesianGradientParameters | None:
    """Return native parameters for one streamed Cartesian Gradient slab."""
    axes = resolve_gradient_axes(
        values, real_x, real_y, real_z, lengths, coordinate_builder,
    )
    resolver = _streamed_threshold_resolver(state)
    return _cartesian_parameters(
        values, real_x.shape, axes, resolver, state.coordinate_bounds,
    )


def build_cartesian_gradient_signed_field(
    field: np.ndarray,
    boundary_field: np.ndarray,
    parameters: CartesianGradientParameters,
    morphology: str,
    phase: str,
) -> np.ndarray | None:
    """Build the exact signed Gradient field in one native CPU pass."""
    return _RUST_GRADIENT_BACKEND.build_cartesian_gradient_signed_field(
        field,
        boundary_field,
        parameters.normalized_axes,
        parameters.start_thresholds,
        effective_middle_thresholds(parameters),
        parameters.end_thresholds,
        parameters.active_axes,
        morphology,
        phase,
    )


def build_cartesian_gradient_field_from_parameters(
    parameters: CartesianGradientParameters,
) -> np.ndarray:
    """Build a Cartesian threshold volume with Rust or an exact NumPy fallback."""
    native = _RUST_GRADIENT_BACKEND.build_cartesian_gradient_field(
        parameters.normalized_axes,
        parameters.start_thresholds,
        effective_middle_thresholds(parameters),
        parameters.end_thresholds,
        parameters.active_axes,
    )
    return native if native is not None else _numpy_cartesian_field(parameters)


def _numpy_cartesian_field(
    parameters: CartesianGradientParameters,
) -> np.ndarray:
    shape = tuple(len(axis) for axis in parameters.normalized_axes)
    active = np.flatnonzero(parameters.active_axes)
    if active.size == 0:
        return np.full(shape, parameters.start_thresholds[0], dtype=np.float32)
    field = np.zeros(shape, dtype=np.float32)
    middles = effective_middle_thresholds(parameters)
    for axis in active:
        index = [None, None, None]
        index[int(axis)] = slice(None)
        coordinate = parameters.normalized_axes[int(axis)][tuple(index)]
        field += _piecewise_threshold(
            coordinate, parameters.start_thresholds[axis],
            middles[axis], parameters.end_thresholds[axis],
        )
    return field / np.float32(active.size)


def effective_middle_thresholds(parameters: CartesianGradientParameters) -> np.ndarray:
    """Return explicit midpoint thresholds or the legacy linear midpoint."""
    if parameters.middle_thresholds is not None:
        return parameters.middle_thresholds
    return (parameters.start_thresholds + parameters.end_thresholds) * np.float32(0.5)


def _axis(
    values: dict[str, Any],
    coordinates: dict[str, tuple[str, np.ndarray]],
    key: str,
) -> GradientAxis:
    label, coordinate = coordinates[key]
    start = float(values.get(f"{key}_start", 20.0))
    end = float(values.get(f"{key}_end", 80.0))
    middle = _optional_float(values.get(f"{key}_middle"))
    return GradientAxis(key, label, coordinate, start, end, middle)


def _profile_axis(
    values: dict[str, Any], coordinates: dict[str, tuple[str, np.ndarray]],
) -> GradientAxis:
    key = spatial_profile_axis(values)
    label, coordinate = coordinates[key]
    points = normalized_spatial_profile(values)
    profile = normalized_profile_coordinates(values, points)
    return GradientAxis(
        key, label, coordinate, points[0].density_percent,
        points[-1].density_percent, None, profile,
    )


def _native_cartesian_field(
    values: dict[str, Any],
    shape: tuple[int, ...],
    axes: tuple[GradientAxis, ...],
    threshold_resolver: ThresholdResolver,
    bounds: CoordinateBounds | None,
) -> np.ndarray | None:
    parameters = _cartesian_parameters(
        values, shape, axes, threshold_resolver, bounds,
    )
    if parameters is None:
        return None
    return _RUST_GRADIENT_BACKEND.build_cartesian_gradient_field(
        parameters.normalized_axes,
        parameters.start_thresholds,
        effective_middle_thresholds(parameters),
        parameters.end_thresholds,
        parameters.active_axes,
    )


def _cartesian_parameters(
    values: dict[str, Any],
    shape: tuple[int, ...],
    axes: tuple[GradientAxis, ...],
    threshold_resolver: ThresholdResolver,
    bounds: CoordinateBounds | None,
) -> CartesianGradientParameters | None:
    if not _native_cartesian_supported(values, shape, axes):
        return None
    axis_map = {axis.key: axis for axis in axes}
    normalized = _normalized_axis_vectors(axis_map, shape, bounds)
    starts = _axis_thresholds(axis_map, threshold_resolver, False)
    ends = _axis_thresholds(axis_map, threshold_resolver, True)
    middles = _middle_axis_thresholds(axis_map, threshold_resolver, starts, ends)
    active = np.array([key in axis_map for key in GRADIENT_AXIS_KEYS], dtype=bool)
    return CartesianGradientParameters(normalized, starts, ends, active, middles)


def _normalized_axis_vectors(
    axis_map: dict[str, GradientAxis],
    shape: tuple[int, ...],
    bounds: CoordinateBounds | None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return tuple(
        _normalized_axis_vector(axis_map.get(key), key, shape, bounds)
        for key in GRADIENT_AXIS_KEYS
    )


def _axis_thresholds(
    axis_map: dict[str, GradientAxis],
    resolver: ThresholdResolver,
    use_end: bool,
) -> np.ndarray:
    return np.array([
        _axis_threshold(axis_map.get(key), resolver, use_end)
        for key in GRADIENT_AXIS_KEYS
    ], dtype=np.float32)


def _middle_axis_thresholds(
    axis_map: dict[str, GradientAxis], resolver: ThresholdResolver,
    starts: np.ndarray, ends: np.ndarray,
) -> np.ndarray:
    return np.array([
        _middle_axis_threshold(axis_map.get(key), resolver, starts[index], ends[index])
        for index, key in enumerate(GRADIENT_AXIS_KEYS)
    ], dtype=np.float32)


def _streamed_threshold_resolver(
    state: StreamedGradientThreshold,
) -> ThresholdResolver:
    return lambda density: state.density_thresholds[float(density)]


def _native_cartesian_supported(
    values: dict[str, Any],
    shape: tuple[int, ...],
    axes: tuple[GradientAxis, ...],
) -> bool:
    return (
        len(shape) == 3
        and str(values.get("gradient_coord_system", "cartesian")) == "cartesian"
        and not values.get("gradient_helical_enabled")
        and not any(axis.profile for axis in axes)
        and not any(axis.spatial_points for axis in axes)
        and all(axis.coordinate.ndim == 3 for axis in axes)
    )


def _normalized_axis_vector(
    axis: GradientAxis | None,
    key: str,
    shape: tuple[int, ...],
    bounds: CoordinateBounds | None,
) -> np.ndarray:
    if axis is None:
        return np.zeros(shape[GRADIENT_AXIS_KEYS.index(key)], dtype=np.float32)
    vector = _axis_vector(axis)
    minimum, maximum = _axis_bounds(axis, bounds)
    return ((vector - minimum) / max(maximum - minimum, GRADIENT_EPSILON)).astype(np.float32)


def _axis_vector(axis: GradientAxis) -> np.ndarray:
    if axis.key == "x":
        return axis.coordinate[:, 0, 0]
    if axis.key == "y":
        return axis.coordinate[0, :, 0]
    return axis.coordinate[0, 0, :]


def _axis_threshold(
    axis: GradientAxis | None,
    resolver: ThresholdResolver,
    use_end: bool,
) -> float:
    if axis is None:
        return 0.0
    density = axis.end_density if use_end else axis.start_density
    return float(resolver(density))


def _middle_axis_threshold(
    axis: GradientAxis | None, resolver: ThresholdResolver,
    start: float, end: float,
) -> float:
    if axis is None or axis.middle_density is None:
        return float((start + end) * 0.5)
    return float(resolver(axis.middle_density))


def _axis_enabled(values: dict[str, Any], key: str) -> bool:
    helical_z = key == "z" and bool(values.get("gradient_helical_enabled", False))
    return bool(values.get(f"grad_{key}", False)) or helical_z


def _with_helical_coordinate(
    values: dict[str, Any],
    coordinates: dict[str, tuple[str, np.ndarray]],
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float],
) -> dict[str, tuple[str, np.ndarray]]:
    if not bool(values.get("gradient_helical_enabled", False)):
        return coordinates
    result = dict(coordinates)
    result["z"] = ("Helical", _helical_coordinate(values, real_x, real_y, real_z, lengths))
    return result


def _helical_coordinate(
    values: dict[str, Any],
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float],
) -> np.ndarray:
    turns = max(float(values.get("gradient_helical_turns", DEFAULT_HELICAL_TURNS)), GRADIENT_EPSILON)
    z_norm = np.clip(real_z, 0.0, lengths[2]) / max(float(lengths[2]), GRADIENT_EPSILON)
    azimuth = np.arctan2(real_y - lengths[1] * 0.5, real_x - lengths[0] * 0.5)
    expected = z_norm * turns * 2.0 * np.pi
    phase = expected % (2.0 * np.pi) - np.pi
    difference = np.arctan2(np.sin(azimuth - phase), np.cos(azimuth - phase))
    return (expected + difference) / (turns * 2.0 * np.pi)


def _axis_threshold_field(
    values: dict[str, Any],
    axis: GradientAxis,
    threshold_resolver: ThresholdResolver,
    bounds: CoordinateBounds | None,
) -> np.ndarray:
    normalized = _normalized_axis(values, axis, bounds)
    if axis.profile:
        return _profile_threshold_field(normalized, axis.profile, threshold_resolver)
    start = np.float32(threshold_resolver(axis.start_density))
    end = np.float32(threshold_resolver(axis.end_density))
    middle = _middle_axis_threshold(axis, threshold_resolver, start, end)
    return _piecewise_threshold(normalized, start, middle, end)


def _profile_threshold_field(
    normalized: np.ndarray,
    profile: tuple[tuple[float, float], ...],
    resolver: ThresholdResolver,
) -> np.ndarray:
    positions = np.asarray([position for position, _ in profile], dtype=np.float32)
    thresholds = np.asarray([resolver(density) for _, density in profile], dtype=np.float32)
    return np.interp(normalized, positions, thresholds).astype(np.float32, copy=False)


def _piecewise_threshold(
    normalized: np.ndarray, start: float, middle: float, end: float,
) -> np.ndarray:
    lower = start + (middle - start) * (normalized * 2.0)
    upper = middle + (end - middle) * ((normalized - 0.5) * 2.0)
    return np.where(normalized <= 0.5, lower, upper).astype(np.float32, copy=False)


def _optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    return float(value)


def _axis_description(axis: GradientAxis) -> str:
    if axis.spatial_points:
        return f"XYZ[{len(axis.spatial_points)} spatial density points]"
    if axis.profile:
        return f"{axis.label}[{len(axis.profile)} spatial density points]"
    if axis.middle_density is None:
        return f"{axis.label}[{axis.start_density:.1f}%->{axis.end_density:.1f}%]"
    return (
        f"{axis.label}[{axis.start_density:.1f}%->{axis.middle_density:.1f}%"
        f"->{axis.end_density:.1f}%]"
    )


def _spatial_threshold_field(axis: GradientAxis, resolver: ThresholdResolver) -> np.ndarray:
    """Interpolate control point thresholds by inverse squared 3D distance."""
    assert axis.coordinate_y is not None and axis.coordinate_z is not None
    weight_sum = np.zeros(axis.coordinate.shape, dtype=np.float64)
    weighted_sum = np.zeros(axis.coordinate.shape, dtype=np.float64)
    exact = np.zeros(axis.coordinate.shape, dtype=bool)
    exact_value = np.zeros(axis.coordinate.shape, dtype=np.float32)
    for point in axis.spatial_points:
        distance_sq = ((axis.coordinate - point.x) ** 2
                       + (axis.coordinate_y - point.y) ** 2
                       + (axis.coordinate_z - point.z) ** 2)
        match = distance_sq <= GRADIENT_EPSILON
        threshold = np.float32(resolver(point.density_percent))
        exact_value[match] = threshold
        exact |= match
        weight = 1.0 / np.maximum(distance_sq, GRADIENT_EPSILON)
        weight_sum += weight
        weighted_sum += weight * threshold
    return np.where(exact, exact_value, weighted_sum / weight_sum).astype(np.float32)


def _normalized_axis(
    values: dict[str, Any],
    axis: GradientAxis,
    bounds: CoordinateBounds | None,
) -> np.ndarray:
    minimum, maximum = _axis_bounds(axis, bounds)
    normalized = (axis.coordinate - minimum) / max(maximum - minimum, GRADIENT_EPSILON)
    if not _soft_helical(values, axis):
        return normalized.astype(np.float32, copy=False)
    sigma = max(float(values.get("gradient_helical_softness", DEFAULT_HELICAL_SOFTNESS)), 0.1)
    from core.tiled_generation_context import tiled_generation_state

    tiled=tiled_generation_state()
    if tiled is not None:
        return tiled.smooth_normalized(normalized,sigma,"nearest")
    softened = gaussian_filter(normalized.astype(np.float32), sigma=sigma, mode="nearest")
    return _renormalized(softened)


def _axis_bounds(axis: GradientAxis, bounds: CoordinateBounds | None) -> tuple[float, float]:
    from core.tiled_generation_context import tiled_generation_state

    tiled = tiled_generation_state()
    if tiled is not None:
        return tiled.axis_bounds(axis)
    if bounds is not None and axis.key in bounds:
        return bounds[axis.key]
    return _finite_bounds(axis.coordinate)


def _finite_bounds(coordinate: np.ndarray) -> tuple[float, float]:
    finite = np.asarray(coordinate)[np.isfinite(coordinate)]
    if not finite.size:
        return 0.0, 0.0
    return float(np.min(finite)), float(np.max(finite))


def _soft_helical(values: dict[str, Any], axis: GradientAxis) -> bool:
    return (
        axis.label == "Helical"
        and bool(values.get("gradient_helical_enabled", False))
        and bool(values.get("gradient_helical_soft", False))
    )


def _renormalized(values: np.ndarray) -> np.ndarray:
    minimum, maximum = _finite_bounds(values)
    return ((values - minimum) / max(maximum - minimum, GRADIENT_EPSILON)).astype(np.float32)


def _helical_description(values: dict[str, Any], description: str) -> str:
    if not bool(values.get("gradient_helical_enabled", False)):
        return description
    turns = max(float(values.get("gradient_helical_turns", DEFAULT_HELICAL_TURNS)), GRADIENT_EPSILON)
    result = f"{description} | Helical turns={turns:.1f}"
    if not bool(values.get("gradient_helical_soft", False)):
        return result
    softness = max(float(values.get("gradient_helical_softness", DEFAULT_HELICAL_SOFTNESS)), 0.1)
    return f"{result} | Soft={softness:.2f}"
