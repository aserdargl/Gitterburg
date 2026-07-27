"""Topology-preserving visual preview data for advanced brick patterns."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from services.texture.advanced_brick_pattern_definition import AdvancedBrickAlignment, AdvancedBrickPattern
from services.texture.advanced_brick_surface import surface_frame
from services.texture.advanced_brick_surface_patches import planar_surface_patches
from services.texture.face_selection import selected_surface_mesh


@dataclass(frozen=True)
class AdvancedBrickVisualPatch:
    """Pair existing surface triangles with physical repeating texture coordinates."""

    surface: Any
    texture_coordinates: np.ndarray


def build_advanced_brick_visual_patches(
    mesh, selected_ids: set[int], pattern: AdvancedBrickPattern, alignment: AdvancedBrickAlignment | None = None
) -> list[AdvancedBrickVisualPatch]:
    """Build texture coordinates over selected triangles without brick geometry."""
    selected = selected_surface_mesh(mesh, selected_ids)
    active_alignment = alignment or AdvancedBrickAlignment()
    patches = planar_surface_patches(selected)
    return [_build_visual_patch(patch, pattern, active_alignment) for patch in patches]


def _build_visual_patch(mesh, pattern, alignment) -> AdvancedBrickVisualPatch:
    """Map one feature patch into a two-row staggered texture tile."""
    _normal, axis_u, axis_v, origin = surface_frame(mesh, alignment)
    local_points = np.asarray(mesh.points, dtype=float) - origin
    u_values = local_points @ axis_u / pattern.horizontal_period_mm()
    v_values = local_points @ axis_v / (pattern.vertical_period_mm() * 2.0)
    coordinates = np.column_stack((u_values, v_values))
    return AdvancedBrickVisualPatch(mesh, coordinates)
