from __future__ import annotations

from collections.abc import Sequence

from dataclasses import dataclass, field
from typing import Any, Union

import numpy as np

from core.analysis import MeshStats
from services.mesh_chunk import MeshChunk


@dataclass
class GeneratedModel:
    """Domain model for generated lattice / CAD geometry output."""

    vertices: np.ndarray
    faces: np.ndarray
    stats: MeshStats
    thickness_field: Union[np.ndarray, float]
    visualization_field: Union[np.ndarray, float, None]
    visualization_label: str
    title: str
    description: str
    profile: dict[str, Any]
    grid_min: tuple[float, float, float]
    grid_max: tuple[float, float, float]
    grid_shape: tuple[int, int, int]
    debug_label: str = ""
    overlay_info: dict[str, Any] | None = None
    field_view_field: Union[np.ndarray, float, None] = None
    field_view_label: str | None = None
    wall_layer_parts: dict[str, dict[str, np.ndarray]] | None = None
    solid_signed_field: np.ndarray | None = None
    solid_point_transform: dict[str, Any] | None = None
    volume_mesh: object | None = None
    mesh_chunks: Sequence[MeshChunk] = ()
    beam_preview_geometry: object | None = None
    beam_lattice_geometry: object | None = None
    step_native_source: object | None = None
    display_mesh: MeshChunk | None = None
    solid_field_store: object | None = None
    raw_field_store: object | None = None
    threshold_field_store: object | None = None
    tpms_support_section: np.ndarray | None = None
    periodic_display: object | None = field(default=None, init=False)
