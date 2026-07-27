from __future__ import annotations

import numpy as np
from scipy.ndimage import map_coordinates


def sample_volume_field(
    field: np.ndarray,
    vertices: np.ndarray,
    grid_min: np.ndarray,
    grid_max: np.ndarray,
) -> np.ndarray:
    """Sample a full-extent 3D scalar field at physical mesh vertices."""
    values = np.asarray(field, dtype=np.float32)
    points = np.asarray(vertices, dtype=np.float32)
    lower = np.asarray(grid_min, dtype=np.float32)
    upper = np.asarray(grid_max, dtype=np.float32)
    span = np.maximum(upper - lower, np.finfo(np.float32).eps)
    normalized = np.clip((points - lower) / span, 0.0, 1.0)
    coordinates = (normalized * (np.asarray(values.shape, dtype=np.float32) - 1.0)).T
    return map_coordinates(values, coordinates, order=1, mode="nearest").astype(np.float32, copy=False)

