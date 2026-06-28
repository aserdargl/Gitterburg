from __future__ import annotations

from typing import Any

import numpy as np

from services.model_physical_thickness import physical_thickness_for_threshold
from services.model_service_constants import (
    FIELD_THICKNESS_KEY,
    THICKNESS_CONTROL_MODE,
    THICKNESS_CONTROL_MODE_KEY,
)


def reported_physical_thickness(
    values: dict[str, Any], field: np.ndarray, threshold: np.ndarray | float,
    mask: np.ndarray, real_x: np.ndarray, real_y: np.ndarray, real_z: np.ndarray,
) -> float:
    """Return user thickness or density-derived physical thickness in millimeters."""
    if str(values.get(THICKNESS_CONTROL_MODE_KEY, "density")) == THICKNESS_CONTROL_MODE:
        return max(float(values.get(FIELD_THICKNESS_KEY, 0.0) or 0.0), 0.0)
    scalar_threshold = representative_threshold(threshold, mask)
    return physical_thickness_for_threshold(field, mask, real_x, real_y, real_z, scalar_threshold)


def representative_threshold(threshold: np.ndarray | float, mask: np.ndarray) -> float:
    """Collapse a scalar-or-field threshold to one representative scalar (mm)."""
    if not isinstance(threshold, np.ndarray):
        return max(float(threshold), 0.0)
    valid = np.asarray(threshold, dtype=float)[np.asarray(mask, dtype=bool)]
    return max(float(np.median(valid)), 0.0) if valid.size else 0.0

