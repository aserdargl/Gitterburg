from __future__ import annotations

from typing import Any

import numpy as np

from services.advanced_porous_resolution_profile_constants import (
    GRID_SIZE_KEY,
    MESH_KEY,
    PROFILE_RESOLUTION_APPLIED_MESH,
    PROFILE_RESOLUTION_APPLIED_POINTS,
    PROFILE_RESOLUTION_APPLIED_X,
    PROFILE_RESOLUTION_APPLIED_Y,
    PROFILE_RESOLUTION_APPLIED_Z,
    PROFILE_RESOLUTION_BUDGET_LIMITED,
    PROFILE_RESOLUTION_POINT_BUDGET,
    PROFILE_RESOLUTION_REQUESTED_MESH,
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
        **_axis_profile(shape),
        **_point_profile(total),
    }


def _requested_mesh(values: dict[str, Any], shape: tuple[int, int, int], base_resolution: int | None) -> float:
    fallback = base_resolution or max(shape)
    return float(values.get(GRID_SIZE_KEY, values.get(MESH_KEY, fallback)))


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
