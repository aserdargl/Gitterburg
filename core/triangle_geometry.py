"""Shared double-precision predicates for indexed surface triangles."""

import numpy as np


def triangle_cross_products(triangles: np.ndarray) -> np.ndarray:
    """Calculate cross products in float64 before any subtraction or multiplication."""
    precise = np.asarray(triangles, dtype=np.float64)
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        return np.cross(precise[:, 1] - precise[:, 0], precise[:, 2] - precise[:, 0])


def zero_area_triangle_mask(vertices: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Identify exact zero cross products without a size-dependent area tolerance."""
    return np.all(triangle_cross_products(vertices[faces]) == 0, axis=1)

