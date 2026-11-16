"""Projection coordinates for geometric texture displacement."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np


HeightSampler = Callable[[np.ndarray, np.ndarray], np.ndarray]


@dataclass(frozen=True)
class TextureTransform:
    """Define repeat, offset, and rotation for projected texture coordinates."""

    scale_u: float = 1.0
    scale_v: float = 1.0
    offset_u: float = 0.0
    offset_v: float = 0.0
    rotation_degrees: float = 0.0


def sample_projected_height(
    points: np.ndarray,
    normals: np.ndarray,
    bounds: tuple[float, ...],
    mode: str,
    sampler: HeightSampler,
    transform: TextureTransform,
    transition_smoothing: float,
) -> np.ndarray:
    """Sample a height field through the requested projection mode."""
    if mode in {"triplanar", "cubic"}:
        return _sample_box_projection(points, normals, bounds, mode, sampler, transform, transition_smoothing)
    u_values, v_values = _single_projection(points, bounds, mode)
    u_values, v_values = transform_coordinates(u_values, v_values, transform)
    return sampler(u_values, v_values)


def transform_coordinates(
    u_values: np.ndarray,
    v_values: np.ndarray,
    transform: TextureTransform,
) -> tuple[np.ndarray, np.ndarray]:
    """Apply independent scale, rotation, and offset to UV coordinates."""
    angle = np.deg2rad(transform.rotation_degrees)
    centered_u = (u_values - 0.5) * transform.scale_u
    centered_v = (v_values - 0.5) * transform.scale_v
    rotated_u = centered_u * np.cos(angle) - centered_v * np.sin(angle)
    rotated_v = centered_u * np.sin(angle) + centered_v * np.cos(angle)
    return rotated_u + 0.5 + transform.offset_u, rotated_v + 0.5 + transform.offset_v


def _sample_box_projection(points, normals, bounds, mode, sampler, transform, smoothing):
    coordinates = _axis_coordinates(points, bounds)
    weights = _axis_weights(normals, mode, smoothing)
    heights = np.zeros(len(points), dtype=float)
    for axis, (u_values, v_values) in enumerate(coordinates):
        mapped_u, mapped_v = transform_coordinates(u_values, v_values, transform)
        heights += weights[:, axis] * sampler(mapped_u, mapped_v)
    return heights


def _axis_coordinates(points, bounds):
    reference_length = _reference_length(bounds)
    x_values = (points[:, 0] - bounds[0]) / reference_length
    y_values = (points[:, 1] - bounds[2]) / reference_length
    z_values = (points[:, 2] - bounds[4]) / reference_length
    return ((y_values, z_values), (x_values, z_values), (x_values, y_values))


def _reference_length(bounds) -> float:
    """Return the smallest physical model span shared by every projection axis."""
    spans = np.asarray((bounds[1] - bounds[0], bounds[3] - bounds[2], bounds[5] - bounds[4]), dtype=float)
    positive_spans = spans[spans > 1.0e-5]
    return float(np.min(positive_spans)) if len(positive_spans) else 1.0e-5


def _axis_weights(normals, mode, smoothing):
    exponent = _blend_exponent(mode, smoothing)
    absolute = np.abs(np.asarray(normals, dtype=float))
    largest = np.max(absolute, axis=1, keepdims=True)
    # Remove normal magnitude before exponentiation to avoid overflow/underflow.
    weights = np.power(absolute / np.where(largest > 0.0, largest, 1.0), exponent)
    totals = np.sum(weights, axis=1, keepdims=True)
    return np.divide(weights, totals, out=np.full_like(weights, 1.0 / 3.0), where=totals > 0.0)


def _blend_exponent(mode: str, smoothing: float) -> float:
    clamped = float(np.clip(smoothing, 0.0, 1.0))
    if mode == "cubic":
        return 32.0 - clamped * 28.0
    return 8.0 - clamped * 7.0


def _single_projection(points, bounds, mode):
    if mode == "cylindrical":
        return _cylindrical_coordinates(points, bounds)
    if mode == "spherical":
        return _spherical_coordinates(points, bounds)
    coordinates = _axis_coordinates(points, bounds)
    if mode not in {"x", "y", "z"}:
        raise ValueError(f"Unsupported texture projection: {mode}")
    return coordinates[{"x": 0, "y": 1, "z": 2}[mode]]


def _cylindrical_coordinates(points, bounds):
    center_x = (bounds[0] + bounds[1]) * 0.5
    center_y = (bounds[2] + bounds[3]) * 0.5
    angles = np.arctan2(points[:, 1] - center_y, points[:, 0] - center_x)
    return (angles / (2.0 * np.pi)) + 0.5, _normalize(points[:, 2], bounds[4], bounds[5])


def _spherical_coordinates(points, bounds):
    center = np.array(((bounds[0] + bounds[1]) * 0.5, (bounds[2] + bounds[3]) * 0.5, (bounds[4] + bounds[5]) * 0.5))
    relative = points - center
    radius = np.linalg.norm(relative, axis=1)
    safe_radius = np.where(radius > 0.0, radius, 1.0)
    u_values = np.arctan2(relative[:, 1], relative[:, 0]) / (2.0 * np.pi) + 0.5
    v_values = np.arccos(np.clip(relative[:, 2] / safe_radius, -1.0, 1.0)) / np.pi
    return u_values, v_values


def _normalize(values, minimum, maximum):
    return (values - minimum) / max(float(maximum - minimum), 1.0e-5)
