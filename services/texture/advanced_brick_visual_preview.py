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
    texture_bounds: tuple[float, float, float, float] | None = None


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
    if pattern.kind == "stone_wall":
        u, v = local_points @ axis_u, local_points @ axis_v
        bounds = (float(u.min()), float(u.max()), float(v.min()), float(v.max()))
        coordinates = np.column_stack(((u - bounds[0]) / max(np.ptp(u), 1e-9), (v - bounds[2]) / max(np.ptp(v), 1e-9)))
        return AdvancedBrickVisualPatch(mesh, coordinates, bounds)
    from services.texture.architectural_patterns import texture_periods
    width, height = texture_periods(pattern)
    u_values = local_points @ axis_u / width
    v_values = local_points @ axis_v / height
    coordinates = np.column_stack((u_values, v_values))
    return AdvancedBrickVisualPatch(mesh, coordinates)
