"""Contact-plane coordinates for independently positioned Fusion boxes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from core.rust_backend import RustGridBackend
from services.merge_methods import MergeContext
from services.model_service_constants import (
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_CENTER_Y_KEY,
    CORE_LAYER_CENTER_Z_KEY,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_WIDTH_Y_KEY,
)

CONTACT_AXIS_NAMES = ("X", "Y", "Z")
CONTACT_SPAN_EPSILON = 1.0e-9
CONTACT_CENTER_TOLERANCE = 1.0e-9
GAUSSIAN_LOCAL_MERGE_KEY = "gaussian_local"
GAUSSIAN_CENTER_DEFAULT = 0.5
GAUSSIAN_CENTER_KEYS = ("center_x", "center_y", "center_z")
_RUST_GEOMETRY = RustGridBackend()


@dataclass(frozen=True)
class FusionContactFrame:
    """Describe the oriented transition axis between two Fusion boxes."""

    axis_index: int
    direction: float
    start: float
    span: float
    boundary: float


def build_fusion_volume_contact_context(
    left: dict[str, Any], right: dict[str, Any], real_coordinates: tuple[np.ndarray, np.ndarray, np.ndarray],
    lengths: tuple[float, float, float], region_index: int, total_regions: int,
) -> MergeContext:
    """Build a merge context whose transition follows the boxes' contact plane."""
    frame = fusion_contact_frame(left, right)
    coordinate = _normalized_coordinate(real_coordinates[frame.axis_index], frame)
    local_center = _normalized_contact_center(left, right, frame, lengths)
    return MergeContext(
        axis=f"Fusion Contact {CONTACT_AXIS_NAMES[frame.axis_index]}", coord=coordinate,
        real_x=real_coordinates[0], real_y=real_coordinates[1], real_z=real_coordinates[2],
        lengths=lengths, boundary_position=frame.boundary,
        region_index=region_index, total_regions=total_regions, local_center=local_center,
    )


def fusion_contact_merge_parameters(method_key: str, params: dict[str, Any], context: MergeContext) -> dict[str, Any]:
    """Return merge parameters with Fusion-local defaults applied."""
    if method_key != GAUSSIAN_LOCAL_MERGE_KEY or context.local_center is None:
        return params
    adjusted = dict(params)
    for key, value in zip(GAUSSIAN_CENTER_KEYS, context.local_center):
        if _is_default_gaussian_center(adjusted.get(key, GAUSSIAN_CENTER_DEFAULT)):
            adjusted[key] = value
    return adjusted


def fusion_contact_frame(left: dict[str, Any], right: dict[str, Any]) -> FusionContactFrame:
    """Return the narrowest-overlap axis and interface of two Fusion boxes."""
    left_min, left_max = _box_bounds(left)
    right_min, right_max = _box_bounds(right)
    axis = int(np.argmin(np.minimum(left_max, right_max) - np.maximum(left_min, right_min)))
    direction = 1.0 if _centers(right)[axis] >= _centers(left)[axis] else -1.0
    start, end = min(left_min[axis], right_min[axis]), max(left_max[axis], right_max[axis])
    interface = _interface(left_min, left_max, right_min, right_max, axis, direction)
    span = max(float(end - start), CONTACT_SPAN_EPSILON)
    boundary = _oriented_value(interface, start, span, direction)
    return FusionContactFrame(axis, direction, float(start), span, boundary)


def _normalized_coordinate(values: np.ndarray, frame: FusionContactFrame) -> np.ndarray:
    values = np.asarray(values, dtype=np.float32)
    reversed_axis = not frame.direction > 0.0
    coordinate = _RUST_GEOMETRY.merge_axial_coordinate(values, frame.start, frame.span, reversed_axis)
    if coordinate is not None:
        return coordinate
    coordinate = (values - frame.start) / frame.span
    return 1.0 - coordinate if reversed_axis else coordinate


def _normalized_contact_center(
    left: dict[str, Any], right: dict[str, Any], frame: FusionContactFrame, lengths: tuple[float, float, float],
) -> tuple[float, float, float]:
    physical = _contact_center(left, right, frame)
    return tuple(float(physical[index]) / max(float(lengths[index]), CONTACT_SPAN_EPSILON) for index in range(3))


def _contact_center(left: dict[str, Any], right: dict[str, Any], frame: FusionContactFrame) -> np.ndarray:
    left_min, left_max = _box_bounds(left)
    right_min, right_max = _box_bounds(right)
    center = np.zeros(3, dtype=float)
    for axis in range(3):
        center[axis] = _axis_contact_center(left_min, left_max, right_min, right_max, axis)
    center[frame.axis_index] = _interface(left_min, left_max, right_min, right_max, frame.axis_index, frame.direction)
    return center


def _axis_contact_center(left_min, left_max, right_min, right_max, axis: int) -> float:
    overlap_min = max(float(left_min[axis]), float(right_min[axis]))
    overlap_max = min(float(left_max[axis]), float(right_max[axis]))
    if overlap_max >= overlap_min:
        return (overlap_min + overlap_max) * 0.5
    return (float(left_min[axis]) + float(left_max[axis]) + float(right_min[axis]) + float(right_max[axis])) * 0.25


def _is_default_gaussian_center(value: Any) -> bool:
    try:
        return abs(float(value) - GAUSSIAN_CENTER_DEFAULT) <= CONTACT_CENTER_TOLERANCE
    except (TypeError, ValueError):
        return False


def _oriented_value(value: float, start: float, span: float, direction: float) -> float:
    normalized = (float(value) - float(start)) / float(span)
    return normalized if direction > 0.0 else 1.0 - normalized


def _interface(left_min, left_max, right_min, right_max, axis: int, direction: float) -> float:
    if direction > 0.0:
        return float(left_max[axis] + right_min[axis]) * 0.5
    return float(left_min[axis] + right_max[axis]) * 0.5


def _box_bounds(structure: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    center = np.asarray(_centers(structure), dtype=float)
    half = np.asarray(_spans(structure), dtype=float) * 0.5
    return center - half, center + half


def _centers(structure: dict[str, Any]) -> tuple[float, float, float]:
    keys = (CORE_LAYER_CENTER_X_KEY, CORE_LAYER_CENTER_Y_KEY, CORE_LAYER_CENTER_Z_KEY)
    return tuple(float(structure.get(key, 0.0) or 0.0) for key in keys)


def _spans(structure: dict[str, Any]) -> tuple[float, float, float]:
    keys = (CORE_LAYER_LENGTH_X_KEY, CORE_LAYER_WIDTH_Y_KEY, CORE_LAYER_HEIGHT_KEY)
    return tuple(max(float(structure.get(key, 0.0) or 0.0), 0.0) for key in keys)
