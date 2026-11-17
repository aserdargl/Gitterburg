from __future__ import annotations

from dataclasses import dataclass
from typing import cast

import numpy as np

from services.model_entities import GeneratedModel
from services.region_project_fields import _contact_axis


AXIS_COUNT = 3
CONTACT_AXIS_EPSILON = 1e-9
DEFAULT_AXES_MAP = (0, 1, 2)
MIN_AXIS_EXTENT = 1e-6


@dataclass(frozen=True)
class ModelBounds:
    """Bounding box values for a generated model."""

    minimum: np.ndarray
    maximum: np.ndarray
    center: np.ndarray


def contact_interphase_bounds(
    left_model: GeneratedModel,
    right_model: GeneratedModel,
    thickness: float,
) -> np.ndarray | None:
    """Return the raw contact interphase bounds for two touching models."""
    left_bounds = _model_bounds(left_model)
    right_bounds = _model_bounds(right_model)
    if left_bounds is None or right_bounds is None:
        return None
    axis_index = _contact_axis_index(left_model, right_model, left_bounds, right_bounds)
    bounds = _axis_contact_bounds(left_bounds, right_bounds, axis_index, thickness)
    _fill_cross_axis_bounds(bounds, left_bounds, right_bounds, axis_index)
    return None if invalid_bounds(bounds) else bounds


def sized_interphase_bounds(bounds: np.ndarray, shape: str, size: float) -> np.ndarray | None:
    """Return bounds adjusted for the requested non-box interphase size."""
    adjusted = np.asarray(bounds, dtype=np.float32).copy()
    if shape == "box" or size <= 0.0:
        return adjusted
    _apply_cross_section_size(adjusted, size)
    return None if invalid_bounds(adjusted) else adjusted


def interphase_axis_index(bounds: np.ndarray) -> int:
    """Return the thin-axis index of an interphase bounds array."""
    extents = np.asarray(bounds[:, 1] - bounds[:, 0], dtype=np.float32)
    return int(np.argmin(np.maximum(extents, MIN_AXIS_EXTENT)))


def cross_axes(axis_index: int) -> tuple[int, int]:
    """Return the two axis indexes perpendicular to the interphase axis."""
    return cast(tuple[int, int], tuple(index for index in range(AXIS_COUNT) if index != axis_index))


def axis_direction(axis_index: int) -> tuple[float, float, float]:
    """Return a unit direction tuple for the selected axis."""
    direction = [0.0] * AXIS_COUNT
    direction[axis_index] = 1.0
    return cast(tuple[float, float, float], tuple(direction))


def center_tuple(bounds: np.ndarray) -> tuple[float, float, float]:
    """Return the center of bounds as a VTK-compatible tuple."""
    center = np.mean(bounds, axis=1)
    return (float(center[0]), float(center[1]), float(center[2]))


def invalid_bounds(bounds: np.ndarray) -> bool:
    """Return whether any bounds axis is too small to build geometry."""
    return bool(np.any((bounds[:, 1] - bounds[:, 0]) <= MIN_AXIS_EXTENT))


def _model_bounds(model: GeneratedModel) -> ModelBounds | None:
    if getattr(model,"mesh_chunks",()):
        from services.model_mesh_parts import model_mesh_bounds

        minimum,maximum=model_mesh_bounds(model)
        return ModelBounds(minimum,maximum,(minimum+maximum)*.5)
    vertices = np.asarray(model.vertices, dtype=np.float32)
    if vertices.size == 0:
        return None
    minimum = np.min(vertices, axis=0)
    maximum = np.max(vertices, axis=0)
    return ModelBounds(minimum, maximum, (minimum + maximum) * 0.5)


def _contact_axis_index(
    left_model: GeneratedModel,
    right_model: GeneratedModel,
    left_bounds: ModelBounds,
    right_bounds: ModelBounds,
) -> int:
    direction = right_bounds.center - left_bounds.center
    axis_index = int(np.argmax(np.abs(direction)))
    if abs(float(direction[axis_index])) >= CONTACT_AXIS_EPSILON:
        return axis_index
    return _fallback_axis_index(left_model, right_model, left_bounds, right_bounds)


def _fallback_axis_index(
    left_model: GeneratedModel,
    right_model: GeneratedModel,
    left_bounds: ModelBounds,
    right_bounds: ModelBounds,
) -> int:
    axis = _contact_axis(left_model, right_model)
    if axis is not None:
        return int(np.argmax(np.abs(axis)))
    extents = np.maximum(left_bounds.maximum, right_bounds.maximum)
    extents -= np.minimum(left_bounds.minimum, right_bounds.minimum)
    return int(np.argmax(extents))


def _axis_contact_bounds(
    left_bounds: ModelBounds,
    right_bounds: ModelBounds,
    axis_index: int,
    thickness: float,
) -> np.ndarray:
    bounds = np.zeros((AXIS_COUNT, 2), dtype=np.float32)
    contact = _contact_center(left_bounds, right_bounds, axis_index)
    half = max(float(thickness), MIN_AXIS_EXTENT) * 0.5
    bounds[axis_index, 0] = contact - half
    bounds[axis_index, 1] = contact + half
    return bounds


def _contact_center(left_bounds: ModelBounds, right_bounds: ModelBounds, axis_index: int) -> float:
    if left_bounds.center[axis_index] <= right_bounds.center[axis_index]:
        left_edge = float(left_bounds.maximum[axis_index])
        right_edge = float(right_bounds.minimum[axis_index])
        return (left_edge + right_edge) * 0.5
    right_edge = float(right_bounds.maximum[axis_index])
    left_edge = float(left_bounds.minimum[axis_index])
    return (right_edge + left_edge) * 0.5


def _fill_cross_axis_bounds(
    bounds: np.ndarray,
    left_bounds: ModelBounds,
    right_bounds: ModelBounds,
    axis_index: int,
) -> None:
    for index in range(AXIS_COUNT):
        if index != axis_index:
            bounds[index] = _cross_axis_bounds(left_bounds, right_bounds, index)


def _cross_axis_bounds(left_bounds: ModelBounds, right_bounds: ModelBounds, index: int) -> tuple[float, float]:
    overlap_min = max(float(left_bounds.minimum[index]), float(right_bounds.minimum[index]))
    overlap_max = min(float(left_bounds.maximum[index]), float(right_bounds.maximum[index]))
    if overlap_max > overlap_min:
        return overlap_min, overlap_max
    minimum = min(float(left_bounds.minimum[index]), float(right_bounds.minimum[index]))
    maximum = max(float(left_bounds.maximum[index]), float(right_bounds.maximum[index]))
    return minimum, maximum


def _apply_cross_section_size(bounds: np.ndarray, size: float) -> None:
    axis_index = interphase_axis_index(bounds)
    for index in range(AXIS_COUNT):
        if index != axis_index:
            _set_centered_axis_size(bounds, index, size)


def _set_centered_axis_size(bounds: np.ndarray, index: int, size: float) -> None:
    center = float((bounds[index, 0] + bounds[index, 1]) * 0.5)
    half = max(size * 0.5, MIN_AXIS_EXTENT)
    bounds[index, 0] = center - half
    bounds[index, 1] = center + half

