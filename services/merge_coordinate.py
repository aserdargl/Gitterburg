from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from core.rust_backend import RustGridBackend
from services.model_service_constants import (
    CORE_LAYER_CARTESIAN,
    CORE_LAYER_CYLINDRICAL,
    CORE_LAYER_SPHERICAL,
    DEFAULT_FUSION_AXIS,
)
from services.fusion_mode_constants import FUSION_NESTED_MERGE_AXIS


MIN_COORDINATE_SPAN = 1e-9
AXIS_INDEX_BY_LABEL = {"X": 0, "Y": 1, "Z": 2}
_RUST_GEOMETRY = RustGridBackend()


@dataclass(frozen=True)
class MergeCoordinate:
    """Normalized merge coordinate and its physical span."""

    label: str
    values: np.ndarray
    physical_span: float


def build_merge_coordinate(
    axis: str,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
) -> MergeCoordinate:
    """Build the normalized coordinate used to place sequential merge regions."""
    label = _normalized_label(axis)
    if label == CORE_LAYER_CARTESIAN:
        return _cartesian_coordinate(real_x, real_y, real_z, lengths)
    if label == FUSION_NESTED_MERGE_AXIS:
        return _nested_xy_coordinate(real_x, real_y, lengths)
    if label == CORE_LAYER_CYLINDRICAL:
        return _cylindrical_coordinate(real_x, real_y, lengths)
    if label == CORE_LAYER_SPHERICAL:
        return _spherical_coordinate(real_x, real_y, real_z, lengths)
    return _axis_coordinate(label, real_x, real_y, real_z, lengths)


def normalized_merge_axis_label(axis: str) -> str:
    """Return a display-safe merge coordinate label."""
    return _normalized_label(axis)


def _normalized_label(axis: str) -> str:
    text = str(axis or DEFAULT_FUSION_AXIS).strip()
    lookup = text.upper().replace("_", " ")
    if lookup in {"CARTESIAN", "BOX SHELL", "CORE SHELL"}:
        return CORE_LAYER_CARTESIAN
    if lookup in {"CYLINDRICAL", "CYLINDER", "RADIAL CYLINDER"}:
        return CORE_LAYER_CYLINDRICAL
    if lookup in {"SPHERICAL", "SPHERE", "RADIAL SPHERE"}:
        return CORE_LAYER_SPHERICAL
    if lookup in {"XY", "NESTED XY"}:
        return FUSION_NESTED_MERGE_AXIS
    return text.upper() if text.upper() in AXIS_INDEX_BY_LABEL else DEFAULT_FUSION_AXIS


def _axis_coordinate(
    label: str,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
) -> MergeCoordinate:
    index = AXIS_INDEX_BY_LABEL.get(label, AXIS_INDEX_BY_LABEL[DEFAULT_FUSION_AXIS])
    fields = (real_x, real_y, real_z)
    span = max(float(_lengths_array(lengths)[index]), MIN_COORDINATE_SPAN)
    values = _RUST_GEOMETRY.merge_axial_coordinate(fields[index], 0.0, span)
    if values is None:
        values = fields[index] / span
    return MergeCoordinate(label, values, span)


def _cartesian_coordinate(
    real_x: np.ndarray,
    real_y: np.ndarray,
    _real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
) -> MergeCoordinate:
    half = np.maximum(_lengths_array(lengths) * 0.5, MIN_COORDINATE_SPAN)
    center_x, center_y = half[:2].tolist()
    span = float(np.min(half[:2]))
    values = _RUST_GEOMETRY.merge_projected_coordinate(
        (real_x, real_y), (center_x, center_y, 0.0), (center_x, center_y, 0.0), "cartesian",
    )
    if values is None:
        coord = np.maximum.reduce([
            np.abs(real_x - center_x) / half[0],
            np.abs(real_y - center_y) / half[1],
        ])
        values = np.clip(coord, 0.0, 1.0)
    return MergeCoordinate(CORE_LAYER_CARTESIAN, values, span)


def _nested_xy_coordinate(
    real_x: np.ndarray,
    real_y: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
) -> MergeCoordinate:
    coordinate = _cartesian_coordinate(real_x, real_y, real_y, lengths)
    return MergeCoordinate(FUSION_NESTED_MERGE_AXIS, coordinate.values, coordinate.physical_span)


def _cylindrical_coordinate(
    real_x: np.ndarray,
    real_y: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
) -> MergeCoordinate:
    half = np.maximum(_lengths_array(lengths)[:2] * 0.5, MIN_COORDINATE_SPAN)
    center_x, center_y = half.tolist()
    span = max(float(np.linalg.norm(half)), MIN_COORDINATE_SPAN)
    values = _RUST_GEOMETRY.merge_projected_coordinate(
        (real_x, real_y), (center_x, center_y, 0.0), (span, 0.0, 0.0), "cylindrical",
    )
    if values is None:
        distance = np.sqrt((real_x - center_x) ** 2 + (real_y - center_y) ** 2)
        values = np.clip(distance / span, 0.0, 1.0)
    return MergeCoordinate(CORE_LAYER_CYLINDRICAL, values, span)


def _spherical_coordinate(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
) -> MergeCoordinate:
    half = np.maximum(_lengths_array(lengths) * 0.5, MIN_COORDINATE_SPAN)
    center_x, center_y, center_z = half.tolist()
    span = max(float(np.linalg.norm(half)), MIN_COORDINATE_SPAN)
    values = _RUST_GEOMETRY.merge_projected_coordinate(
        (real_x, real_y, real_z), (center_x, center_y, center_z), (span, 0.0, 0.0), "spherical",
    )
    if values is None:
        distance = np.sqrt((real_x - center_x) ** 2 + (real_y - center_y) ** 2 + (real_z - center_z) ** 2)
        values = np.clip(distance / span, 0.0, 1.0)
    return MergeCoordinate(CORE_LAYER_SPHERICAL, values, span)


def _lengths_array(lengths: Any) -> np.ndarray:
    values = np.asarray(lengths, dtype=np.float32).reshape(-1)
    return np.asarray(values[:3], dtype=np.float32)
