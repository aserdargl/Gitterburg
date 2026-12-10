from __future__ import annotations

from typing import Any

import numpy as np

from core.rust_backend import RustGridBackend, VolumeParameters
from services.model_service_constants import (
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_CENTER_Y_KEY,
    CORE_LAYER_CENTER_Z_KEY,
    CORE_LAYER_DEFAULT_SPAN_MM,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_HEIGHT_Z_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_RANGE_FROM_KEY,
    CORE_LAYER_RANGE_TO_KEY,
    CORE_LAYER_SUBTRACT_ENABLED_KEY,
    CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY,
    CORE_LAYER_VOLUME_BOX,
    CORE_LAYER_VOLUME_CYLINDER,
    CORE_LAYER_VOLUME_SHAPE_KEY,
    CORE_LAYER_VOLUME_SHAPES,
    CORE_LAYER_VOLUME_SPHERE,
    CORE_LAYER_WIDTH_Y_KEY,
)


_RUST_GEOMETRY = RustGridBackend()
_MIN_VOLUME_SPAN = 1e-9


def core_layer_structure_has_physical_range(structure: dict[str, Any]) -> bool:
    """Return whether a structure carries physical Core Layer range values."""
    return CORE_LAYER_RANGE_FROM_KEY in structure and CORE_LAYER_RANGE_TO_KEY in structure


def core_layer_structures_have_physical_ranges(structures: list[dict[str, Any]]) -> bool:
    """Return whether every Core Layer structure has physical range values."""
    return bool(structures) and all(core_layer_structure_has_physical_range(structure) for structure in structures)


def core_layer_structure_has_volume(structure: dict[str, Any]) -> bool:
    """Return whether a structure carries explicit box volume values."""
    return all(key in structure for key in _volume_keys())


def core_layer_structures_have_volumes(structures: list[dict[str, Any]]) -> bool:
    """Return whether every Core Layer structure has explicit box values."""
    return bool(structures) and all(core_layer_structure_has_volume(structure) for structure in structures)


def core_layer_volume_bounds(structures: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray]:
    """Return the min and max XYZ bounds for explicit Core Layer boxes."""
    boxes = [_box_bounds(structure, "") for structure in structures]
    if not boxes:
        fallback = np.zeros(3, dtype=float)
        return fallback, fallback
    mins, maxs = zip(*boxes)
    return np.min(np.asarray(mins, dtype=float), axis=0), np.max(np.asarray(maxs, dtype=float), axis=0)


def core_layer_volume_priority_items(items: list[Any], structures: list[dict[str, Any]]) -> list[tuple[Any, dict[str, Any]]]:
    """Return item/structure pairs ordered from larger outer volumes to smaller inner volumes."""
    pairs = list(zip(items, structures))
    return sorted(pairs, key=lambda pair: _volume_size(pair[1]), reverse=True)


def apply_core_layer_dimensions(values: dict[str, Any]) -> dict[str, Any]:
    """Return values with cuboid dimensions derived from physical Core Layer ranges."""
    structures = list(values.get("structures", []))
    if core_layer_structures_have_volumes(structures):
        return _apply_core_layer_volume_dimensions(values, structures)
    if not core_layer_structures_have_physical_ranges(structures):
        return values
    next_values = dict(values)
    next_values["length"] = max(_max_range_to(structures) * 2.0, CORE_LAYER_DEFAULT_SPAN_MM)
    next_values["width"] = next_values["length"]
    next_values["height"] = max(_max_height_z(structures), CORE_LAYER_DEFAULT_SPAN_MM)
    return next_values


def core_layer_volume_mask(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    structure: dict[str, Any],
) -> np.ndarray:
    """Return the explicit volume mask for one Core Layer structure."""
    axes = (real_x, real_y, real_z)
    volume = _volume_parameters(structure, "")
    cutout = _volume_parameters(structure, "subtract_") if structure.get(CORE_LAYER_SUBTRACT_ENABLED_KEY, False) else None
    native = _RUST_GEOMETRY.merge_volume_mask(axes, volume, cutout)
    if native is not None:
        return native
    mask = _volume_mask(axes, volume)
    if cutout is None:
        return mask
    return mask & ~_volume_mask(axes, cutout)


def core_layer_volume_coordinate(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    structure: dict[str, Any],
) -> np.ndarray:
    """Return a normalized coordinate that reaches one at the volume boundary."""
    volume = _volume_parameters(structure, "")
    native = _RUST_GEOMETRY.merge_volume_coordinate((real_x, real_y, real_z), volume, _MIN_VOLUME_SPAN)
    if native is not None:
        return native
    shape, (cx, cy, cz), (hx, hy, hz) = volume
    if shape == CORE_LAYER_VOLUME_CYLINDER:
        radial = np.hypot(real_x - cx, real_y - cy) / max(hx, _MIN_VOLUME_SPAN)
        axial = np.abs(real_z - cz) / max(hz, _MIN_VOLUME_SPAN)
        return np.maximum(radial, axial).astype(np.float32, copy=False)
    if shape == CORE_LAYER_VOLUME_SPHERE:
        distance = np.sqrt((real_x - cx) ** 2 + (real_y - cy) ** 2 + (real_z - cz) ** 2)
        return (distance / max(hx, _MIN_VOLUME_SPAN)).astype(np.float32, copy=False)
    half_size = np.maximum(np.asarray((hx, hy, hz), dtype=float), _MIN_VOLUME_SPAN)
    offsets = np.stack((np.abs(real_x - cx), np.abs(real_y - cy), np.abs(real_z - cz)))
    return np.max(offsets / half_size.reshape((-1,) + (1,) * real_x.ndim), axis=0).astype(np.float32)


def core_layer_region_mask(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    structure: dict[str, Any],
) -> np.ndarray:
    """Return the physical XY/Z mask for one Core Layer structure."""
    length_z = float(lengths[2])
    center = (float(lengths[0]) * 0.5, float(lengths[1]) * 0.5, length_z * 0.5)
    limits = (_range_from(structure), _range_to(structure))
    half_height = _height_z(structure, length_z) * 0.5
    native = _RUST_GEOMETRY.merge_range_mask(
        (real_x, real_y, real_z), center, limits, half_height,
    )
    if native is not None:
        return native
    coord = np.maximum(np.abs(real_x - center[0]), np.abs(real_y - center[1]))
    z_coord = np.abs(real_z - center[2])
    return (coord >= limits[0]) & (coord <= limits[1]) & (z_coord <= half_height)


def _apply_core_layer_volume_dimensions(values: dict[str, Any], structures: list[dict[str, Any]]) -> dict[str, Any]:
    bounds_min, bounds_max = core_layer_volume_bounds(structures)
    spans = bounds_max - bounds_min
    next_values = dict(values)
    next_values["length"] = float(spans[0])
    next_values["width"] = float(spans[1])
    next_values["height"] = float(spans[2])
    return next_values


def _volume_parameters(structure: dict[str, Any], prefix: str) -> VolumeParameters:
    shape = _volume_shape(structure, prefix)
    center = _box_center(structure, prefix)
    if shape == CORE_LAYER_VOLUME_CYLINDER:
        radius = _radius(structure, prefix)
        half_size = (radius, radius, _positive(structure, f"{prefix}{CORE_LAYER_HEIGHT_KEY}") * 0.5)
    elif shape == CORE_LAYER_VOLUME_SPHERE:
        radius = _radius(structure, prefix)
        half_size = (radius, radius, radius)
    else:
        sx, sy, sz = _box_size(structure, prefix)
        half_size = (sx * 0.5, sy * 0.5, sz * 0.5)
    return shape, center, half_size


def _volume_mask(
    axes: tuple[np.ndarray, np.ndarray, np.ndarray],
    volume: VolumeParameters,
) -> np.ndarray:
    real_x, real_y, real_z = axes
    shape, (cx, cy, cz), (hx, hy, hz) = volume
    if shape == CORE_LAYER_VOLUME_CYLINDER:
        radial = np.sqrt((real_x - cx) ** 2 + (real_y - cy) ** 2)
        return (radial <= hx) & (np.abs(real_z - cz) <= hz)
    if shape == CORE_LAYER_VOLUME_SPHERE:
        distance = np.sqrt((real_x - cx) ** 2 + (real_y - cy) ** 2 + (real_z - cz) ** 2)
        return distance <= hx
    return (np.abs(real_x - cx) <= hx) & (np.abs(real_y - cy) <= hy) & (np.abs(real_z - cz) <= hz)


def _box_center(structure: dict[str, Any], prefix: str) -> tuple[float, float, float]:
    return (
        _number(structure, f"{prefix}{CORE_LAYER_CENTER_X_KEY}"),
        _number(structure, f"{prefix}{CORE_LAYER_CENTER_Y_KEY}"),
        _number(structure, f"{prefix}{CORE_LAYER_CENTER_Z_KEY}"),
    )


def _box_size(structure: dict[str, Any], prefix: str) -> tuple[float, float, float]:
    return (
        _positive(structure, f"{prefix}{CORE_LAYER_LENGTH_X_KEY}"),
        _positive(structure, f"{prefix}{CORE_LAYER_WIDTH_Y_KEY}"),
        _positive(structure, f"{prefix}{CORE_LAYER_HEIGHT_KEY}"),
    )


def _box_bounds(structure: dict[str, Any], prefix: str) -> tuple[np.ndarray, np.ndarray]:
    shape = _volume_shape(structure, prefix)
    if shape == CORE_LAYER_VOLUME_CYLINDER:
        return _cylinder_bounds(structure, prefix)
    if shape == CORE_LAYER_VOLUME_SPHERE:
        return _sphere_bounds(structure, prefix)
    center = np.asarray(_box_center(structure, prefix), dtype=float)
    half_size = np.asarray(_box_size(structure, prefix), dtype=float) * 0.5
    return center - half_size, center + half_size


def _cylinder_bounds(structure: dict[str, Any], prefix: str) -> tuple[np.ndarray, np.ndarray]:
    center = np.asarray(_box_center(structure, prefix), dtype=float)
    radius = _radius(structure, prefix)
    half_size = np.asarray([radius, radius, _positive(structure, f"{prefix}{CORE_LAYER_HEIGHT_KEY}") * 0.5])
    return center - half_size, center + half_size


def _sphere_bounds(structure: dict[str, Any], prefix: str) -> tuple[np.ndarray, np.ndarray]:
    center = np.asarray(_box_center(structure, prefix), dtype=float)
    radius = _radius(structure, prefix)
    half_size = np.asarray([radius, radius, radius], dtype=float)
    return center - half_size, center + half_size


def _volume_size(structure: dict[str, Any]) -> float:
    shape = _volume_shape(structure, "")
    if shape == CORE_LAYER_VOLUME_CYLINDER:
        return float(np.pi * (_radius(structure, "") ** 2) * _positive(structure, CORE_LAYER_HEIGHT_KEY))
    if shape == CORE_LAYER_VOLUME_SPHERE:
        return float((4.0 / 3.0) * np.pi * (_radius(structure, "") ** 3))
    return float(np.prod(np.maximum(np.asarray(_box_size(structure, ""), dtype=float), 0.0)))


def _volume_shape(structure: dict[str, Any], prefix: str) -> str:
    key = CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY if prefix else CORE_LAYER_VOLUME_SHAPE_KEY
    value = str(structure.get(key, CORE_LAYER_VOLUME_BOX) or CORE_LAYER_VOLUME_BOX)
    return value if value in CORE_LAYER_VOLUME_SHAPES else CORE_LAYER_VOLUME_BOX


def _radius(structure: dict[str, Any], prefix: str) -> float:
    return _positive(structure, f"{prefix}{CORE_LAYER_LENGTH_X_KEY}") * 0.5


def _positive(structure: dict[str, Any], key: str) -> float:
    return max(_number(structure, key), 0.0)


def _number(structure: dict[str, Any], key: str) -> float:
    return float(structure.get(key, 0.0) or 0.0)


def _volume_keys() -> tuple[str, ...]:
    return (CORE_LAYER_CENTER_X_KEY, CORE_LAYER_CENTER_Y_KEY, CORE_LAYER_CENTER_Z_KEY, CORE_LAYER_LENGTH_X_KEY, CORE_LAYER_WIDTH_Y_KEY, CORE_LAYER_HEIGHT_KEY)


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
