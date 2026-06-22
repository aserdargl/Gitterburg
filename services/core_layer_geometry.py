from __future__ import annotations

from typing import Any

import numpy as np

from services.model_service_constants import (
    CORE_LAYER_DEFAULT_SPAN_MM,
    CORE_LAYER_HEIGHT_Z_KEY,
    CORE_LAYER_RANGE_FROM_KEY,
    CORE_LAYER_RANGE_TO_KEY,
)


def core_layer_structure_has_physical_range(structure: dict[str, Any]) -> bool:
    """Return whether a structure carries physical Core Layer range values."""
    return CORE_LAYER_RANGE_FROM_KEY in structure and CORE_LAYER_RANGE_TO_KEY in structure


def core_layer_structures_have_physical_ranges(structures: list[dict[str, Any]]) -> bool:
    """Return whether every Core Layer structure has physical range values."""
    return bool(structures) and all(core_layer_structure_has_physical_range(structure) for structure in structures)


def apply_core_layer_dimensions(values: dict[str, Any]) -> dict[str, Any]:
    """Return values with cuboid dimensions derived from physical Core Layer ranges."""
    structures = list(values.get("structures", []))
    if not core_layer_structures_have_physical_ranges(structures):
        return values
    next_values = dict(values)
    next_values["length"] = max(_max_range_to(structures) * 2.0, CORE_LAYER_DEFAULT_SPAN_MM)
    next_values["width"] = next_values["length"]
    next_values["height"] = max(_max_height_z(structures), CORE_LAYER_DEFAULT_SPAN_MM)
    return next_values


def core_layer_region_mask(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    structure: dict[str, Any],
) -> np.ndarray:
    """Return the physical XY/Z mask for one Core Layer structure."""
    coord = _xy_half_distance(real_x, real_y, lengths)
    z_coord = np.abs(real_z - (float(lengths[2]) * 0.5))
    return (
        (coord >= _range_from(structure))
        & (coord <= _range_to(structure))
        & (z_coord <= (_height_z(structure, float(lengths[2])) * 0.5))
    )


def _xy_half_distance(
    real_x: np.ndarray,
    real_y: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
) -> np.ndarray:
    center_x = float(lengths[0]) * 0.5
    center_y = float(lengths[1]) * 0.5
    return np.maximum(np.abs(real_x - center_x), np.abs(real_y - center_y))


def _range_from(structure: dict[str, Any]) -> float:
    return max(float(structure.get(CORE_LAYER_RANGE_FROM_KEY, 0.0) or 0.0), 0.0)


def _range_to(structure: dict[str, Any]) -> float:
    return max(float(structure.get(CORE_LAYER_RANGE_TO_KEY, CORE_LAYER_DEFAULT_SPAN_MM) or 0.0), 0.0)


def _height_z(structure: dict[str, Any], default: float) -> float:
    return max(float(structure.get(CORE_LAYER_HEIGHT_Z_KEY, default) or default), 0.0)


def _max_range_to(structures: list[dict[str, Any]]) -> float:
    return max((_range_to(structure) for structure in structures), default=CORE_LAYER_DEFAULT_SPAN_MM)


def _max_height_z(structures: list[dict[str, Any]]) -> float:
    return max((_height_z(structure, CORE_LAYER_DEFAULT_SPAN_MM) for structure in structures), default=CORE_LAYER_DEFAULT_SPAN_MM)
