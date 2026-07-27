from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class MeshChunk:
    """One independently renderable part of a generated surface mesh."""

    vertices: np.ndarray
    faces: np.ndarray

