from __future__ import annotations

from typing import Any

import numpy as np

from services.advanced_porous_boundary_constants import (
    BOUNDARY_CUBOID,
    BOUNDARY_CYLINDRICAL,
    BOUNDARY_KEY,
    BOUNDARY_LAYER_DIRECTION_KEY,
    BOUNDARY_LAYER_SIDES_KEY,
    BOUNDARY_LAYER_THICKNESS_KEY,
    BOUNDARY_LAYERS_ENABLED_KEY,
    BOUNDARY_SPHERICAL,
    DEFAULT_BOUNDARY_DIRECTION,
    DEFAULT_RADIUS,
    DEFAULT_SIDE_KEYS,
    MIN_RADIUS_SCALE,
    MIN_SPACING,
    OUTWARD_DIRECTION,
    RADIUS_KEY,
)


def boundary_mask(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: tuple[float, float, float],
    boundary: str,
    radius: float,
) -> np.ndarray:
    """Return the base boundary mask for an advanced porous volume."""
    if boundary == BOUNDARY_CUBOID:
        return np.ones(real_x.shape, dtype=bool)
    if boundary == BOUNDARY_SPHERICAL:
        return _spherical_boundary_mask(real_x, real_y, real_z, lengths, radius)
    return _cylindrical_boundary_mask(real_x, real_y, lengths, radius)


def boundary_layer_pad_voxels(
    values: dict[str, Any],
    lengths: tuple[float, float, float],
    shape: tuple[int, int, int],
) -> tuple[int, int, int, int, int, int]:
    """Return outward boundary-layer padding in voxel counts."""
    if not _outward_boundary_layers_enabled(values):
        return (0, 0, 0, 0, 0, 0)
    thickness = _layer_thickness(values)
    if thickness <= 0.0:
        return (0, 0, 0, 0, 0, 0)
    voxels = _pad_voxels(lengths, shape, thickness)
    return _pad_for_boundary(values, voxels)


def normalized_boundary_layer_sides(values: dict[str, Any], boundary: str) -> dict[str, bool]:
    """Return normalized side flags for advanced porous boundary layers."""
    raw = values.get(BOUNDARY_LAYER_SIDES_KEY, {}) or {}
    sides = {key: bool(raw.get(key, False)) for key in DEFAULT_SIDE_KEYS}
    if boundary == BOUNDARY_SPHERICAL:
        return _normalized_spherical_sides(sides, raw)
    if boundary == BOUNDARY_CYLINDRICAL:
        return _normalized_cylindrical_sides(sides)
    return _normalized_cuboid_sides(sides)


def boundary_layer_mask(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: tuple[float, float, float],
    values: dict[str, Any],
) -> np.ndarray:
    """Return voxels added or removed by advanced porous boundary layers."""
    thickness = _layer_thickness(values)
    if not values.get(BOUNDARY_LAYERS_ENABLED_KEY) or thickness <= 0.0:
        return np.zeros(real_x.shape, dtype=bool)
    return _active_boundary_layer_mask(real_x, real_y, real_z, lengths, values, thickness)


def _active_boundary_layer_mask(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: tuple[float, float, float],
    values: dict[str, Any],
    thickness: float,
) -> np.ndarray:
    boundary = str(values.get(BOUNDARY_KEY, BOUNDARY_CUBOID))
    sides = normalized_boundary_layer_sides(values, boundary)
    if boundary == BOUNDARY_SPHERICAL:
        return _spherical_layer_mask(real_x, real_y, real_z, lengths, values, sides, thickness)
    if boundary == BOUNDARY_CYLINDRICAL:
        return _cylindrical_layer_mask(real_x, real_y, real_z, lengths, values, sides, thickness)
    return _cuboid_layer_mask(real_x, real_y, real_z, lengths, sides, thickness, _is_outward(values))


def _spherical_boundary_mask(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: tuple[float, float, float],
    radius: float,
) -> np.ndarray:
    cx, cy, cz = _center(lengths)
    effective_radius = max(float(radius), min(lengths) * MIN_RADIUS_SCALE)
    return ((real_x - cx) ** 2 + (real_y - cy) ** 2 + (real_z - cz) ** 2) <= effective_radius ** 2


def _cylindrical_boundary_mask(
    real_x: np.ndarray,
    real_y: np.ndarray,
    lengths: tuple[float, float, float],
    radius: float,
) -> np.ndarray:
    cx, cy, _cz = _center(lengths)
    effective_radius = max(float(radius), min(lengths[0], lengths[1]) * MIN_RADIUS_SCALE)
    return ((real_x - cx) ** 2 + (real_y - cy) ** 2) <= effective_radius ** 2


def _outward_boundary_layers_enabled(values: dict[str, Any]) -> bool:
    return bool(values.get(BOUNDARY_LAYERS_ENABLED_KEY)) and _is_outward(values)


def _is_outward(values: dict[str, Any]) -> bool:
    return str(values.get(BOUNDARY_LAYER_DIRECTION_KEY, DEFAULT_BOUNDARY_DIRECTION)).lower() == OUTWARD_DIRECTION


def _layer_thickness(values: dict[str, Any]) -> float:
    return max(float(values.get(BOUNDARY_LAYER_THICKNESS_KEY, 0.0) or 0.0), 0.0)


def _pad_voxels(
    lengths: tuple[float, float, float],
    shape: tuple[int, int, int],
    thickness: float,
) -> tuple[int, int, int]:
    steps = (
        max(lengths[0] / max(shape[0] - 1, 1), MIN_SPACING),
        max(lengths[1] / max(shape[1] - 1, 1), MIN_SPACING),
        max(lengths[2] / max(shape[2] - 1, 1), MIN_SPACING),
    )
    return (
        max(1, int(round(thickness / steps[0]))),
        max(1, int(round(thickness / steps[1]))),
        max(1, int(round(thickness / steps[2]))),
    )


def _pad_for_boundary(values: dict[str, Any], voxels: tuple[int, int, int]) -> tuple[int, int, int, int, int, int]:
    boundary = str(values.get(BOUNDARY_KEY, BOUNDARY_CUBOID))
    sides = normalized_boundary_layer_sides(values, boundary)
    if boundary == BOUNDARY_SPHERICAL:
        return _spherical_pad(voxels, sides)
    if boundary == BOUNDARY_CYLINDRICAL:
        return _cylindrical_pad(voxels, sides)
    return _cuboid_pad(voxels, sides)


def _spherical_pad(voxels: tuple[int, int, int], sides: dict[str, bool]) -> tuple[int, int, int, int, int, int]:
    return (voxels[0], voxels[0], voxels[1], voxels[1], voxels[2], voxels[2]) if sides["sphere"] else (0, 0, 0, 0, 0, 0)


def _cylindrical_pad(voxels: tuple[int, int, int], sides: dict[str, bool]) -> tuple[int, int, int, int, int, int]:
    radial = bool(sides.get("radial", True))
    return (voxels[0] if radial else 0, voxels[0] if radial else 0, voxels[1] if radial else 0, voxels[1] if radial else 0, voxels[2] if sides["zmin"] else 0, voxels[2] if sides["zmax"] else 0)


def _cuboid_pad(voxels: tuple[int, int, int], sides: dict[str, bool]) -> tuple[int, int, int, int, int, int]:
    return (voxels[0] if sides["xmin"] else 0, voxels[0] if sides["xmax"] else 0, voxels[1] if sides["ymin"] else 0, voxels[1] if sides["ymax"] else 0, voxels[2] if sides["zmin"] else 0, voxels[2] if sides["zmax"] else 0)


def _normalized_spherical_sides(sides: dict[str, bool], raw: dict[str, Any]) -> dict[str, bool]:
    return {**{key: False for key in sides}, "sphere": bool(sides["sphere"] or any(sides.values()) or not raw)}


def _normalized_cylindrical_sides(sides: dict[str, bool]) -> dict[str, bool]:
    normalized = {key: False for key in sides}
    normalized.update({"radial": sides["radial"], "zmin": sides["zmin"], "zmax": sides["zmax"]})
    if not (sides["radial"] or sides["zmin"] or sides["zmax"]):
        normalized["radial"] = True
    return normalized


def _normalized_cuboid_sides(sides: dict[str, bool]) -> dict[str, bool]:
    normalized = {key: (sides[key] if key in {"xmin", "xmax", "ymin", "ymax", "zmin", "zmax"} else False) for key in sides}
    if not any(normalized[key] for key in ("xmin", "xmax", "ymin", "ymax", "zmin", "zmax")):
        normalized.update({"zmin": True, "zmax": True})
    return normalized


def _spherical_layer_mask(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: tuple[float, float, float],
    values: dict[str, Any],
    sides: dict[str, bool],
    thickness: float,
) -> np.ndarray:
    if not sides["sphere"]:
        return np.zeros(real_x.shape, dtype=bool)
    radius = _spherical_radius(values, lengths)
    dist = _spherical_distance(real_x, real_y, real_z, lengths)
    return _layer_interval(dist, radius, thickness, _is_outward(values))


def _spherical_radius(values: dict[str, Any], lengths: tuple[float, float, float]) -> float:
    radius = float(values.get(RADIUS_KEY, DEFAULT_RADIUS))
    return radius if radius > 0 else min(lengths) * MIN_RADIUS_SCALE


def _spherical_distance(real_x: np.ndarray, real_y: np.ndarray, real_z: np.ndarray, lengths: tuple[float, float, float]) -> np.ndarray:
    cx, cy, cz = _center(lengths)
    return np.sqrt((real_x - cx) ** 2 + (real_y - cy) ** 2 + (real_z - cz) ** 2)


def _layer_interval(distance: np.ndarray, radius: float, thickness: float, outward: bool) -> np.ndarray:
    lower = radius if outward else max(radius - thickness, 0.0)
    upper = radius + thickness if outward else radius
    return (distance >= lower) & (distance <= upper)


def _cylindrical_layer_mask(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: tuple[float, float, float],
    values: dict[str, Any],
    sides: dict[str, bool],
    thickness: float,
) -> np.ndarray:
    radius = _cylindrical_radius(values, lengths)
    radial = _cylindrical_distance(real_x, real_y, lengths)
    original = _cylindrical_original(radial, real_z, radius, lengths[2])
    if _is_outward(values):
        return _cylindrical_expanded(radial, real_z, radius, lengths[2], sides, thickness) & ~original
    return original & ~_cylindrical_inner(radial, real_z, radius, lengths[2], sides, thickness)


def _cylindrical_radius(values: dict[str, Any], lengths: tuple[float, float, float]) -> float:
    radius = float(values.get(RADIUS_KEY, DEFAULT_RADIUS))
    return radius if radius > 0 else min(lengths[0], lengths[1]) * MIN_RADIUS_SCALE


def _cylindrical_distance(real_x: np.ndarray, real_y: np.ndarray, lengths: tuple[float, float, float]) -> np.ndarray:
    cx, cy, _cz = _center(lengths)
    return np.sqrt((real_x - cx) ** 2 + (real_y - cy) ** 2)


def _cylindrical_original(radial: np.ndarray, real_z: np.ndarray, radius: float, height: float) -> np.ndarray:
    return (radial <= radius) & (real_z >= 0.0) & (real_z <= height)


def _cylindrical_expanded(
    radial: np.ndarray,
    real_z: np.ndarray,
    radius: float,
    height: float,
    sides: dict[str, bool],
    thickness: float,
) -> np.ndarray:
    return (radial <= radius + (thickness if sides["radial"] else 0.0)) & (real_z >= (-thickness if sides["zmin"] else 0.0)) & (real_z <= (height + thickness if sides["zmax"] else height))


def _cylindrical_inner(
    radial: np.ndarray,
    real_z: np.ndarray,
    radius: float,
    height: float,
    sides: dict[str, bool],
    thickness: float,
) -> np.ndarray:
    return (radial <= max(radius - (thickness if sides["radial"] else 0.0), 0.0)) & (real_z >= (thickness if sides["zmin"] else 0.0)) & (real_z <= (height - thickness if sides["zmax"] else height))


def _cuboid_layer_mask(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: tuple[float, float, float],
    sides: dict[str, bool],
    thickness: float,
    outward: bool,
) -> np.ndarray:
    original = _cuboid_original(real_x, real_y, real_z, lengths)
    if outward:
        return _cuboid_expanded(real_x, real_y, real_z, lengths, sides, thickness) & ~original
    return original & ~_cuboid_inner(real_x, real_y, real_z, lengths, sides, thickness)


def _cuboid_original(real_x: np.ndarray, real_y: np.ndarray, real_z: np.ndarray, lengths: tuple[float, float, float]) -> np.ndarray:
    lx, ly, lz = lengths
    return (real_x >= 0.0) & (real_x <= lx) & (real_y >= 0.0) & (real_y <= ly) & (real_z >= 0.0) & (real_z <= lz)


def _cuboid_expanded(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: tuple[float, float, float],
    sides: dict[str, bool],
    thickness: float,
) -> np.ndarray:
    lx, ly, lz = lengths
    return (real_x >= (-thickness if sides["xmin"] else 0.0)) & (real_x <= (lx + thickness if sides["xmax"] else lx)) & (real_y >= (-thickness if sides["ymin"] else 0.0)) & (real_y <= (ly + thickness if sides["ymax"] else ly)) & (real_z >= (-thickness if sides["zmin"] else 0.0)) & (real_z <= (lz + thickness if sides["zmax"] else lz))


def _cuboid_inner(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: tuple[float, float, float],
    sides: dict[str, bool],
    thickness: float,
) -> np.ndarray:
    lx, ly, lz = lengths
    return (real_x >= (thickness if sides["xmin"] else 0.0)) & (real_x <= (lx - thickness if sides["xmax"] else lx)) & (real_y >= (thickness if sides["ymin"] else 0.0)) & (real_y <= (ly - thickness if sides["ymax"] else ly)) & (real_z >= (thickness if sides["zmin"] else 0.0)) & (real_z <= (lz - thickness if sides["zmax"] else lz))


def _center(lengths: tuple[float, float, float]) -> tuple[float, float, float]:
    return lengths[0] * 0.5, lengths[1] * 0.5, lengths[2] * 0.5
