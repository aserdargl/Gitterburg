from __future__ import annotations

from typing import Any

import numpy as np

from services.mesh_spacing import normalized_mesh_spacing

from services.advanced_porous_resolution_profile_constants import (
    GRID_SIZE_KEY,
    MESH_KEY,
    PROFILE_RESOLUTION_APPLIED_MESH,
    PROFILE_RESOLUTION_APPLIED_POINTS,
    PROFILE_RESOLUTION_APPLIED_SPACING_MM,
    PROFILE_RESOLUTION_APPLIED_X,
    PROFILE_RESOLUTION_APPLIED_Y,
    PROFILE_RESOLUTION_APPLIED_Z,
    PROFILE_RESOLUTION_BUDGET_LIMITED,
    PROFILE_RESOLUTION_POINT_BUDGET,
    PROFILE_RESOLUTION_REQUESTED_MESH,
    PROFILE_RESOLUTION_REQUESTED_SPACING_MM,
    PROFILE_RESOLUTION_REQUESTED_POINTS,
    PROFILE_RESOLUTION_REQUESTED_X,
    PROFILE_RESOLUTION_REQUESTED_Y,
    PROFILE_RESOLUTION_REQUESTED_Z,
    PROFILE_ZERO,
)


def build_advanced_porous_resolution_profile(
    values: dict[str, Any],
    shape: tuple[int, int, int],
    base_resolution: int | None = None,
) -> dict[str, float]:
    """Build the resolution profile for advanced porous generated models."""
    total = _total_points(shape)
    return {
        PROFILE_RESOLUTION_REQUESTED_MESH: _requested_mesh(values, shape, base_resolution),
        PROFILE_RESOLUTION_APPLIED_MESH: float(min(int(value) for value in shape)),
        PROFILE_RESOLUTION_REQUESTED_SPACING_MM: _requested_spacing(values, shape),
        PROFILE_RESOLUTION_APPLIED_SPACING_MM: _applied_spacing(values, shape),
        **_axis_profile(shape),
        **_point_profile(total),
    }


def _requested_mesh(values: dict[str, Any], shape: tuple[int, int, int], base_resolution: int | None) -> float:
    fallback = base_resolution or max(shape)
    if GRID_SIZE_KEY in values:
        return float(values[GRID_SIZE_KEY])
    if MESH_KEY in values:
        return float(_resolution_from_spacing(values, shape))
    return float(fallback)


def _requested_spacing(values: dict[str, Any], shape: tuple[int, int, int]) -> float:
    if MESH_KEY in values:
        return normalized_mesh_spacing(values[MESH_KEY])
    return _applied_spacing(values, shape)


def _applied_spacing(values: dict[str, Any], shape: tuple[int, int, int]) -> float:
    lengths = np.asarray([values.get("length", 1.0), values.get("width", 1.0), values.get("height", 1.0)], dtype=float)
    return float(np.max(lengths / np.maximum(np.asarray(shape, dtype=float), 1.0)))


def _resolution_from_spacing(values: dict[str, Any], shape: tuple[int, int, int]) -> int:
    spacing = normalized_mesh_spacing(values.get(MESH_KEY, 1.0))
    lengths = [float(values.get("length", 1.0)), float(values.get("width", 1.0)), float(values.get("height", 1.0))]
    return max(max(shape), int(round(max(lengths) / spacing)))


def _axis_profile(shape: tuple[int, int, int]) -> dict[str, float]:
    return {
        PROFILE_RESOLUTION_REQUESTED_X: float(shape[0]),
        PROFILE_RESOLUTION_REQUESTED_Y: float(shape[1]),
        PROFILE_RESOLUTION_REQUESTED_Z: float(shape[2]),
        PROFILE_RESOLUTION_APPLIED_X: float(shape[0]),
        PROFILE_RESOLUTION_APPLIED_Y: float(shape[1]),
        PROFILE_RESOLUTION_APPLIED_Z: float(shape[2]),
    }


def _point_profile(total: int) -> dict[str, float]:
    return {
        PROFILE_RESOLUTION_REQUESTED_POINTS: float(total),
        PROFILE_RESOLUTION_APPLIED_POINTS: float(total),
        PROFILE_RESOLUTION_POINT_BUDGET: PROFILE_ZERO,
        PROFILE_RESOLUTION_BUDGET_LIMITED: PROFILE_ZERO,
    }


def _total_points(shape: tuple[int, int, int]) -> int:
    return int(np.prod(np.asarray(shape, dtype=np.int64)))
