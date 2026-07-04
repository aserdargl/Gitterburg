from __future__ import annotations

from typing import Any

import numpy as np

from services.result import Result
from services.signed_field_volume_mesher import SignedFieldVolumeInput
from services.solid_volume_constants import (
    SIGNED_FIELD_ATTRIBUTE,
    SOLID_VOLUME_FIELD_REQUIRED_MESSAGE,
)


def solid_volume_input_from_model(model: object | None) -> Result[SignedFieldVolumeInput]:
    """Return the exact generated material field required for volume meshing."""
    field = getattr(model, SIGNED_FIELD_ATTRIBUTE, None)
    if not isinstance(field, np.ndarray):
        return Result.fail(SOLID_VOLUME_FIELD_REQUIRED_MESSAGE)
    input_data = SignedFieldVolumeInput(
        signed_field=np.asarray(field, dtype=np.float32),
        grid_min=_float3(getattr(model, "grid_min", None)),
        grid_max=_float3(getattr(model, "grid_max", None)),
    )
    return Result.ok(input_data)


def _float3(values: Any) -> tuple[float, float, float]:
    array = np.asarray(values, dtype=float).reshape(-1)
    if array.size != 3:
        return (float("nan"), float("nan"), float("nan"))
    return (float(array[0]), float(array[1]), float(array[2]))

