from __future__ import annotations

import numpy as np

from services.mesh_scalar_sampling import sample_volume_field


def scalar_values_for_vertices(model: object, field_name: str) -> np.ndarray:
    """Sample one model scalar field at the generated mesh vertices."""
    vertices = np.asarray(getattr(model, "vertices"), dtype=np.float32).reshape(-1, 3)
    field = getattr(model, field_name, None)
    if field is None:
        return _fallback_values(model, field_name, len(vertices))
    values = np.asarray(field, dtype=np.float32)
    sampled = _sample_values(model, vertices, values)
    return sampled.astype(np.float32, copy=False)


def _fallback_values(model: object, field_name: str, count: int) -> np.ndarray:
    if field_name != "visualization_field":
        return np.asarray([], dtype=np.float32)
    stats = getattr(model, "stats", None)
    density = float(getattr(stats, "relative_density", 0.0)) * 100.0
    return np.full(count, density, dtype=np.float32)


def scalar_label(model: object, label_name: str, fallback: str) -> str:
    """Return a stable reader-facing label for one scalar payload."""
    return str(getattr(model, label_name, None) or fallback)


def _sample_values(model: object, vertices: np.ndarray, values: np.ndarray) -> np.ndarray:
    if values.ndim == 0:
        return np.full(len(vertices), float(values), dtype=np.float32)
    if values.ndim == 1 and len(values) == len(vertices):
        return values
    if values.ndim != 3:
        return np.asarray([], dtype=np.float32)
    lower = np.asarray(getattr(model, "grid_min"), dtype=np.float32)
    upper = np.asarray(getattr(model, "grid_max"), dtype=np.float32)
    return sample_volume_field(values, vertices, lower, upper)
