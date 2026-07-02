"""Signed-field complement operation for generated geometry."""

import numpy as np


def complement_signed_field(
    signed_field: np.ndarray,
    boundary_field: np.ndarray,
) -> np.ndarray:
    """Swap solid and void while preserving the selected outer boundary."""
    complemented = np.negative(signed_field, dtype=np.float32)
    np.maximum(complemented, boundary_field, out=complemented)
    return complemented

