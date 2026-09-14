"""Render mesh with source BRep topology identifiers."""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class CadTopologyMesh:
    """Associate every render triangle with its source BRep face."""

    vertices: np.ndarray
    faces: np.ndarray
    face_identifiers: np.ndarray

