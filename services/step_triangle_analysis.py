"""Classify export triangles without float32 norm underflow."""

import numpy as np
from core.triangle_geometry import triangle_cross_products


def triangle_area_masks(triangles: np.ndarray) -> tuple[np.ndarray, ...]:
    """Return coincident, collinear, float32-only zero and arithmetic-failure masks."""
    precise = triangles.astype(np.float64)
    coincident = (np.all(precise[:, 0] == precise[:, 1], axis=1)
                  | np.all(precise[:, 1] == precise[:, 2], axis=1)
                  | np.all(precise[:, 0] == precise[:, 2], axis=1))
    normals = triangle_cross_products(precise)
    reliable = np.all(np.isfinite(normals), axis=1)
    zero = np.all(normals == 0, axis=1)
    legacy_zero = _float32_zero_mask(triangles)
    return coincident, zero & ~coincident, legacy_zero & ~zero & reliable, ~reliable


def _cross_products(triangles):
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        return np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])


def _float32_zero_mask(triangles):
    if triangles.dtype != np.dtype(np.float32):
        return np.zeros(len(triangles), dtype=bool)
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        return np.linalg.norm(_cross_products(triangles), axis=1) == 0
