"""Surface-following brick-grid construction for advanced brick patterns."""

from __future__ import annotations

import numpy as np
import pyvista as pv

from services.texture.advanced_brick_pattern_definition import AdvancedBrickPattern
from services.texture.advanced_brick_surface_patches import is_planar_patch, planar_surface_patches


BRICK_BOUNDARY_TOLERANCE = 1e-7

def surface_frame(mesh, alignment):
    """Return the local corner frame inferred for one surface patch."""
    return alignment.frame_for(mesh, anchor_to_corner=is_planar_patch(mesh))


def build_surface_following_proxy(mesh, pattern: AdvancedBrickPattern, alignment):
    """Tile each sharp-edge patch with its own corner-anchored brick grid."""
    faces = []
    for patch in planar_surface_patches(mesh):
        _normal, axis_u, axis_v, center = surface_frame(patch, alignment)
        for rectangle in _brick_rectangles(patch, axis_u, axis_v, center, pattern):
            clipped = _clip_to_rectangle(patch, rectangle, axis_u, axis_v, center)
            if clipped.n_cells:
                faces.append(_offset_surface(clipped, pattern.relief_mm))
    return _merge_surfaces(faces)


def _offset_surface(faces, relief_mm):
    """Offset one clipped surface patch along its interpolated local normals."""
    offset = faces.compute_normals(point_normals=True, cell_normals=False, inplace=False)
    offset.points += offset.point_data["Normals"] * relief_mm
    return offset


def _brick_rectangles(mesh, axis_u, axis_v, center, pattern):
    """Yield every local brick rectangle intersecting the selection bounds."""
    local = np.asarray(mesh.points, dtype=float) - center
    u_values, v_values = local @ axis_u, local @ axis_v
    minimum, maximum = (float(u_values.min()), float(v_values.min())), (float(u_values.max()), float(v_values.max()))
    start_v = np.floor(minimum[1] / pattern.vertical_period_mm()) * pattern.vertical_period_mm()
    for row, v0 in enumerate(np.arange(start_v, maximum[1], pattern.vertical_period_mm())):
        shift = pattern.width_mm * 0.5 if row % 2 else 0.0
        start_u = np.floor((minimum[0] + shift) / pattern.horizontal_period_mm()) * pattern.horizontal_period_mm() - shift
        for u0 in np.arange(start_u, maximum[0], pattern.horizontal_period_mm()):
            u1, v1 = u0 + pattern.width_mm, v0 + pattern.height_mm
            clipped = max(u0, minimum[0]), min(u1, maximum[0]), max(v0, minimum[1]), min(v1, maximum[1])
            if _has_usable_brick_area(clipped):
                yield clipped


def _has_usable_brick_area(rectangle) -> bool:
    return rectangle[1] - rectangle[0] > BRICK_BOUNDARY_TOLERANCE and rectangle[3] - rectangle[2] > BRICK_BOUNDARY_TOLERANCE


def _clip_to_rectangle(mesh, rectangle, axis_u, axis_v, center):
    """Clip one planar selection to one brick rectangle without global cut growth."""
    u0, u1, v0, v1 = rectangle
    clipped = mesh.clip(normal=-axis_u, origin=center + axis_u * u0)
    clipped = clipped.clip(normal=axis_u, origin=center + axis_u * u1)
    clipped = clipped.clip(normal=-axis_v, origin=center + axis_v * v0)
    return clipped.clip(normal=axis_v, origin=center + axis_v * v1).extract_surface(algorithm="dataset_surface").triangulate()


def _merge_surfaces(surfaces):
    """Merge detached curved-surface brick skins without joining mortar gaps."""
    if not surfaces:
        return pv.PolyData()
    merged = surfaces[0]
    for surface in surfaces[1:]:
        merged = merged.merge(surface, merge_points=False)
    return merged
