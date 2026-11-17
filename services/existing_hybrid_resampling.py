"""Sample a generated source field on a larger physical Assembly grid."""

from __future__ import annotations

import numpy as np
from scipy.ndimage import map_coordinates

from services.existing_hybrid_source import ExistingHybridSource
from services.model_service_constants import (
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_CENTER_Y_KEY,
    CORE_LAYER_CENTER_Z_KEY,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_WIDTH_Y_KEY,
)

_CENTER_KEYS = (CORE_LAYER_CENTER_X_KEY, CORE_LAYER_CENTER_Y_KEY, CORE_LAYER_CENTER_Z_KEY)
_SIZE_KEYS = (CORE_LAYER_LENGTH_X_KEY, CORE_LAYER_WIDTH_Y_KEY, CORE_LAYER_HEIGHT_KEY)


def resample_existing_fields(
    source: ExistingHybridSource,
    structure: dict,
    coordinates: tuple[np.ndarray, np.ndarray, np.ndarray],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Map the exact Normal field into its positioned Assembly volume."""
    source_lengths = tuple(float(source.base_values[key]) for key in ("length", "width", "height"))
    origin = tuple(float(structure[center]) - float(structure[size]) * 0.5
                   for center, size in zip(_CENTER_KEYS, _SIZE_KEYS))
    indices = tuple((coordinate - start) * (count - 1) / length
                    for coordinate, start, count, length in
                    zip(coordinates, origin, source.grid_shape, source_lengths))
    return tuple(field.sample(indices,mode="nearest") if hasattr(field,"sample") else
                 map_coordinates(field, indices, order=1, mode="nearest").astype(np.float32)
                 for field in (source.raw_field, source.threshold_field, source.signed_field))
