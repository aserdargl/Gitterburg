"""Validate signed-field volume meshing inputs."""

from __future__ import annotations

import numpy as np

from services.signed_field_volume_input import SignedFieldVolumeInput
from services.solid_volume_constants import (
    SIGNED_FIELD_ISO_VALUE,
    SIGNED_FIELD_MIN_AXIS_POINTS,
    SOLID_VOLUME_EMPTY_MESSAGE,
    SOLID_VOLUME_INVALID_BOUNDS_MESSAGE,
    SOLID_VOLUME_INVALID_FIELD_MESSAGE,
)


def signed_field_volume_validation_error(
    input_data: SignedFieldVolumeInput,
) -> str | None:
    """Return the first signed-field volume validation error."""
    field = np.asarray(input_data.signed_field)
    if field.ndim != 3 or min(field.shape) < SIGNED_FIELD_MIN_AXIS_POINTS:
        return SOLID_VOLUME_INVALID_FIELD_MESSAGE
    if not np.isfinite(field).all():
        return SOLID_VOLUME_INVALID_FIELD_MESSAGE
    if not np.any(field <= SIGNED_FIELD_ISO_VALUE):
        return SOLID_VOLUME_EMPTY_MESSAGE
    return _bounds_error(input_data)


def _bounds_error(input_data: SignedFieldVolumeInput) -> str | None:
    lower = np.asarray(input_data.grid_min, dtype=float).reshape(-1)
    upper = np.asarray(input_data.grid_max, dtype=float).reshape(-1)
    if lower.size != 3 or upper.size != 3:
        return SOLID_VOLUME_INVALID_BOUNDS_MESSAGE
    if not np.isfinite(lower).all() or not np.isfinite(upper).all():
        return SOLID_VOLUME_INVALID_BOUNDS_MESSAGE
    return None if np.all(upper > lower) else SOLID_VOLUME_INVALID_BOUNDS_MESSAGE

