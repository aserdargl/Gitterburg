from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from core.analysis import MeshStats


@dataclass
class AdvancedPorousModel:
    """Generated model returned by advanced porous generators."""

    vertices: np.ndarray
    faces: np.ndarray
    stats: MeshStats
    thickness_field: float
    visualization_field: float | np.ndarray | None
    visualization_label: str
    title: str
    description: str
    profile: dict[str, float]
    grid_min: tuple[float, float, float]
    grid_max: tuple[float, float, float]
    grid_shape: tuple[int, int, int]
    solid_signed_field: np.ndarray | None = None
    solid_point_transform: dict | None = None
