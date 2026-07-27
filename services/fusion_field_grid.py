from __future__ import annotations

import numpy as np

from services.model_grid_builder import ModelGrid


def build_fusion_field_grid(
    phase_coordinates: tuple[np.ndarray, np.ndarray, np.ndarray],
    real_coordinates: tuple[np.ndarray, np.ndarray, np.ndarray],
    mask: np.ndarray,
) -> ModelGrid:
    """Build the minimal canonical grid required by field accelerators."""
    shape = phase_coordinates[0].shape
    return ModelGrid(
        *phase_coordinates,
        *real_coordinates,
        mask,
        np.zeros(shape, dtype=np.float32),
        np.asarray(shape, dtype=np.int64),
        1.0,
        np.asarray(shape, dtype=np.float64),
    )

