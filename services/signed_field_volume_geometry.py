"""Grid geometry shared by signed-field volume meshers."""

from __future__ import annotations

import numpy as np

from services.signed_field_volume_input import SignedFieldVolumeInput


def signed_field_grid_spacing(
    input_data: SignedFieldVolumeInput,
) -> tuple[float, float, float]:
    """Return physical spacing for the signed-field point grid."""
    shape = np.asarray(input_data.signed_field.shape, dtype=float)
    lower = np.asarray(input_data.grid_min, dtype=float)
    upper = np.asarray(input_data.grid_max, dtype=float)
    values = (upper - lower) / (shape - 1.0)
    return (float(values[0]), float(values[1]), float(values[2]))

