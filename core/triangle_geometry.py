"""Shared double-precision predicates for indexed surface triangles."""

import numpy as np

TRIANGLE_PREDICATE_BATCH_SIZE = 262_144


def triangle_cross_products(triangles: np.ndarray) -> np.ndarray:
    """Calculate cross products in float64 before any subtraction or multiplication."""
    precise = np.asarray(triangles, dtype=np.float64)
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        return np.cross(precise[:, 1] - precise[:, 0], precise[:, 2] - precise[:, 0])


def zero_area_triangle_mask(vertices: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Identify exact zero cross products with bounded float64 working arrays."""
    result = np.empty(len(faces), dtype=bool)
    for start in range(0, len(faces), TRIANGLE_PREDICATE_BATCH_SIZE):
        stop = start + TRIANGLE_PREDICATE_BATCH_SIZE
        result[start:stop] = _zero_area_batch(vertices, faces[start:stop])
    return result


def _zero_area_batch(vertices: np.ndarray, faces: np.ndarray) -> np.ndarray:
    origin = np.asarray(vertices[faces[:, 0]], dtype=np.float64)
    first = np.asarray(vertices[faces[:, 1]], dtype=np.float64)
    second = np.asarray(vertices[faces[:, 2]], dtype=np.float64)
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        first -= origin
        second -= origin
        del origin
        result = np.ones(len(faces), dtype=bool)
        for axis, other in ((1, 2), (2, 0), (0, 1)):
            cross = first[:, axis] * second[:, other] - first[:, other] * second[:, axis]
            result &= cross == 0
    return result
