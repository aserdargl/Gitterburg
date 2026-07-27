"""Input contract for exact signed-field volume meshing."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class SignedFieldVolumeInput:
    """Scalar material field and its physical grid bounds."""

    signed_field: np.ndarray
    grid_min: tuple[float, float, float]
    grid_max: tuple[float, float, float]
    point_extent: tuple[int, int, int, int, int, int] | None = None
