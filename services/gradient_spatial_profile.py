"""Validation and normalization for Cartesian Gradient density profiles."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from services.gradient_spatial_profile_constants import (
    GRADIENT_PROFILE_AXES,
    GRADIENT_PROFILE_AXIS_KEY,
    GRADIENT_PROFILE_ENABLED_KEY,
    GRADIENT_PROFILE_MIN_POINTS,
    GRADIENT_PROFILE_POINTS_KEY,
)


@dataclass(frozen=True)
class GradientProfilePoint:
    """One physical position and its requested relative density."""

    position_mm: float
    density_percent: float


@dataclass(frozen=True)
class GradientSpatialPoint:
    """A Cartesian control point with a target density."""

    x: float
    y: float
    z: float
    density_percent: float


def spatial_profile_enabled(values: dict[str, Any]) -> bool:
    """Return whether an applicable Cartesian density profile is active."""
    return bool(values.get(GRADIENT_PROFILE_ENABLED_KEY, False))


def normalized_spatial_profile(values: dict[str, Any]) -> tuple[GradientProfilePoint, ...]:
    """Return the active profile sorted by physical position."""
    raw_points = values.get(GRADIENT_PROFILE_POINTS_KEY, ())
    points = tuple(_profile_point(item) for item in raw_points)
    return tuple(sorted(points, key=lambda point: point.position_mm))


def spatial_profile_axis(values: dict[str, Any]) -> str:
    """Return the validated Cartesian profile axis key."""
    axis = str(values.get(GRADIENT_PROFILE_AXIS_KEY, "z")).lower()
    return axis if axis in (*GRADIENT_PROFILE_AXES, "xyz") else "z"


def normalized_spatial_points(values: dict[str, Any]) -> tuple[GradientSpatialPoint, ...]:
    """Read Cartesian point coordinates in physical millimeters."""
    return tuple(GradientSpatialPoint(
        float(item["x"]), float(item["y"]), float(item["z"]),
        float(item["density"]),
    ) for item in values.get(GRADIENT_PROFILE_POINTS_KEY, ()))


def validate_spatial_profile(values: dict[str, Any]) -> None:
    """Raise a readable error when the active profile is invalid."""
    if not spatial_profile_enabled(values):
        return
    _validate_profile_context(values)
    if spatial_profile_axis(values) == "xyz":
        _validate_spatial_points(values, normalized_spatial_points(values))
        return
    points = normalized_spatial_profile(values)
    _validate_profile_points(points, _axis_length(values))


def normalized_profile_coordinates(
    values: dict[str, Any], points: tuple[GradientProfilePoint, ...],
) -> tuple[tuple[float, float], ...]:
    """Convert physical profile positions to normalized axis coordinates."""
    length = _axis_length(values)
    return tuple((point.position_mm / length, point.density_percent) for point in points)


def _profile_point(value: Any) -> GradientProfilePoint:
    if isinstance(value, dict):
        return GradientProfilePoint(float(value["position"]), float(value["density"]))
    position, density = value
    return GradientProfilePoint(float(position), float(density))


def _validate_profile_context(values: dict[str, Any]) -> None:
    if values.get("gradient_coord_system", "cartesian") != "cartesian":
        raise ValueError("Advanced Gradient Settings requires Cartesian coordinates.")
    if values.get("gradient_mode", "density") != "density":
        raise ValueError("Advanced Gradient Settings requires Density mode.")


def _validate_spatial_points(
    values: dict[str, Any], points: tuple[GradientSpatialPoint, ...],
) -> None:
    if len(points) < GRADIENT_PROFILE_MIN_POINTS:
        raise ValueError("Advanced Gradient Settings requires at least two profile points.")
    lengths = tuple(float(values.get(key, 0.0)) for key in ("length", "width", "height"))
    if any(length <= 0 for length in lengths):
        raise ValueError("Advanced Gradient XYZ dimensions must be greater than 0 mm.")
    coordinates = tuple((point.x, point.y, point.z) for point in points)
    if len(set(coordinates)) != len(coordinates):
        raise ValueError("Advanced Gradient XYZ coordinates must be unique.")
    if any(not all(0 <= position <= length for position, length in zip(coordinate, lengths))
           for coordinate in coordinates):
        raise ValueError("Advanced Gradient XYZ coordinates must be inside the sample.")
    if any(not 0 < point.density_percent < 100 for point in points):
        raise ValueError("Advanced Gradient density must be between 0 and 100%.")


def _validate_profile_points(
    points: tuple[GradientProfilePoint, ...], axis_length: float,
) -> None:
    if len(points) < GRADIENT_PROFILE_MIN_POINTS:
        raise ValueError("Advanced Gradient Settings requires at least two profile points.")
    _validate_profile_ranges(points, axis_length)
    if len({point.position_mm for point in points}) != len(points):
        raise ValueError("Advanced Gradient positions must be unique.")


def _validate_profile_ranges(
    points: tuple[GradientProfilePoint, ...], axis_length: float,
) -> None:
    if any(not 0.0 <= point.position_mm <= axis_length for point in points):
        raise ValueError(f"Advanced Gradient positions must be between 0 and {axis_length:g} mm.")
    if any(not 0.0 < point.density_percent < 100.0 for point in points):
        raise ValueError("Advanced Gradient density must be between 0 and 100%.")


def _axis_length(values: dict[str, Any]) -> float:
    key = {"x": "length", "y": "width", "z": "height"}[spatial_profile_axis(values)]
    length = float(values.get(key, 0.0))
    if length <= 0.0:
        raise ValueError("Advanced Gradient axis length must be greater than 0 mm.")
    return length
