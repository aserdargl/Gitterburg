"""Domain representation for a mesh-free beam preview."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class BeamPreviewGeometry:
    """Store instanced beam transforms without triangle geometry."""

    centers: np.ndarray
    directions: np.ndarray
    lengths: np.ndarray
    nodes: np.ndarray
    radius: float
    bounds: tuple[float, float, float, float, float, float]

