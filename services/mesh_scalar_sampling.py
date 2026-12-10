from __future__ import annotations

import numpy as np

from core.rust_backend import RustGridBackend
from services.volume_sampling import sample_volume


_RUST_SAMPLER = RustGridBackend()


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
    native_samples = _RUST_SAMPLER.sample_mesh_scalar_field(values, points, lower, upper)
    if native_samples is not None:
        return native_samples
    span = np.maximum(upper - lower, np.finfo(np.float32).eps)
    normalized = np.clip((points - lower) / span, 0.0, 1.0)
    coordinates = (normalized * (np.asarray(values.shape, dtype=np.float32) - 1.0)).T
    return sample_volume(values, tuple(coordinates))

