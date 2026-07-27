from __future__ import annotations

from typing import Any

from services.model_service_constants import (
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_CENTER_Y_KEY,
    CORE_LAYER_CENTER_Z_KEY,
    CORE_LAYER_COORDINATES_ENABLED_KEY,
    CORE_LAYER_HALF_SCALE,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_STACK_BASE_Z_MM,
    CORE_LAYER_VOLUME_CYLINDER,
    CORE_LAYER_VOLUME_SHAPE_KEY,
    CORE_LAYER_VOLUME_SPHERE,
    CORE_LAYER_WIDTH_Y_KEY,
)
from services.fusion_mode_constants import (
    FUSION_ARRANGEMENT_KEY,
    FUSION_ARRANGEMENT_NESTED,
)

NESTED_PLANAR_SIZE_KEYS = (
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_WIDTH_Y_KEY,
)


def apply_core_layer_z_stack(values: dict[str, Any]) -> dict[str, Any]:
    """Return Coordinate Off volumes in their selected Fusion arrangement."""
    structures = values.get("structures")
    if values.get(CORE_LAYER_COORDINATES_ENABLED_KEY) is not False:
        return values
    if not isinstance(structures, list) or not structures:
        return values
    if values.get(FUSION_ARRANGEMENT_KEY) == FUSION_ARRANGEMENT_NESTED:
        return _nested_values(values, structures)
    stacked_values = dict(values)
    stacked_values["structures"] = _stacked_structures(structures)
    return stacked_values


def _nested_values(values: dict[str, Any], structures: list[dict[str, Any]]) -> dict[str, Any]:
    next_values = dict(values)
    next_values["structures"] = _nested_structures(structures)
    return next_values


def _nested_structures(structures: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Expand each Nested layer into its cumulative outer volume."""
    cumulative = _cumulative_nested_structures(structures)
    center_xy = _nested_center_xy(cumulative)
    return [_with_nested_center(structure, center_xy) for structure in cumulative]


def _cumulative_nested_structures(structures: list[dict[str, Any]]) -> list[dict[str, Any]]:
    totals = [0.0, 0.0]
    cumulative = []
    for structure in structures:
        item = dict(structure)
        totals = [total + _positive_size(item, key) for total, key in zip(totals, NESTED_PLANAR_SIZE_KEYS)]
        item.update(dict(zip(NESTED_PLANAR_SIZE_KEYS, totals)))
        _normalize_nested_shape(item)
        cumulative.append(item)
    return cumulative


def _normalize_nested_shape(structure: dict[str, Any]) -> None:
    if structure.get(CORE_LAYER_VOLUME_SHAPE_KEY) == CORE_LAYER_VOLUME_SPHERE:
        structure[CORE_LAYER_VOLUME_SHAPE_KEY] = CORE_LAYER_VOLUME_CYLINDER


def _nested_center_xy(structures: list[dict[str, Any]]) -> tuple[float, float]:
    return (
        _maximum_size(structures, CORE_LAYER_LENGTH_X_KEY) * CORE_LAYER_HALF_SCALE,
        _maximum_size(structures, CORE_LAYER_WIDTH_Y_KEY) * CORE_LAYER_HALF_SCALE,
    )


def _with_nested_center(structure: dict[str, Any], center_xy: tuple[float, float]) -> dict[str, Any]:
    item = dict(structure)
    item.update({
        CORE_LAYER_CENTER_X_KEY: center_xy[0],
        CORE_LAYER_CENTER_Y_KEY: center_xy[1],
        CORE_LAYER_CENTER_Z_KEY: _positive_size(item, CORE_LAYER_HEIGHT_KEY) * CORE_LAYER_HALF_SCALE,
    })
    return item


def _stacked_structures(structures: list[dict[str, Any]]) -> list[dict[str, Any]]:
    stacked = []
    base_z = CORE_LAYER_STACK_BASE_Z_MM
    center_x = _maximum_size(structures, CORE_LAYER_LENGTH_X_KEY) * CORE_LAYER_HALF_SCALE
    center_y = _maximum_size(structures, CORE_LAYER_WIDTH_Y_KEY) * CORE_LAYER_HALF_SCALE
    for structure in structures:
        item = dict(structure)
        height = max(float(item.get(CORE_LAYER_HEIGHT_KEY, 0.0) or 0.0), 0.0)
        item.update(_stack_center(center_x, center_y, base_z, height))
        stacked.append(item)
        base_z += height
    return stacked


def _maximum_size(structures: list[dict[str, Any]], key: str) -> float:
    sizes = (max(float(item.get(key, 0.0) or 0.0), 0.0) for item in structures)
    return max(sizes, default=0.0)


def _positive_size(structure: dict[str, Any], key: str) -> float:
    return max(float(structure.get(key, 0.0) or 0.0), 0.0)


def _stack_center(center_x: float, center_y: float, base_z: float, height: float) -> dict[str, float]:
    return {
        CORE_LAYER_CENTER_X_KEY: center_x,
        CORE_LAYER_CENTER_Y_KEY: center_y,
        CORE_LAYER_CENTER_Z_KEY: base_z + (height * CORE_LAYER_HALF_SCALE),
    }
