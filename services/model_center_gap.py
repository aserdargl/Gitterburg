"""Centered physical gap preparation for TPMS sheet structures."""

from typing import Any

import numpy as np

from services.model_physical_thickness import physical_thickness_for_threshold, threshold_for_physical_thickness
from services.model_service_constants import CENTER_GAP_ENABLED_KEY, CENTER_GAP_MM_KEY


def center_gap_threshold(
    values: dict[str, Any], field: np.ndarray, mask: np.ndarray,
    real_x: np.ndarray, real_y: np.ndarray, real_z: np.ndarray,
    outer_threshold: float,
) -> float | None:
    """Return the implicit half-gap threshold after validating physical fit."""
    if not values.get(CENTER_GAP_ENABLED_KEY):
        return None
    gap = max(float(values.get(CENTER_GAP_MM_KEY, 0.0) or 0.0), 0.0)
    thickness = physical_thickness_for_threshold(field, mask, real_x, real_y, real_z, outer_threshold)
    if gap >= thickness:
        raise ValueError(f"Gap ({gap:.3g} mm) must be smaller than TPMS thickness ({thickness:.3g} mm).")
    return threshold_for_physical_thickness(field, mask, real_x, real_y, real_z, gap)

