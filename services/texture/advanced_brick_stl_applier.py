"""Append closed brick shells to an existing STL-compatible surface mesh."""

from __future__ import annotations

import numpy as np
import pyvista as pv

from services.task_cancellation import raise_if_task_cancelled
from services.texture.advanced_brick_pattern_definition import AdvancedBrickAlignment, AdvancedBrickPattern
from services.texture.advanced_brick_surface import build_surface_following_proxy
from services.texture.face_selection import selected_surface_mesh
from services.texture.advanced_brick_visual_constants import (
    ADVANCED_BRICK_REGION_ARRAY,
    ADVANCED_BRICK_REGION_BASE,
    ADVANCED_BRICK_REGION_RELIEF,
)

BRICK_BASE_OVERLAP_RATIO = 0.25
DEGENERATE_TRIANGLE_AREA_TOLERANCE = 1e-10


def apply_bricks_to_stl_mesh(mesh, selected_ids: set[int], pattern: AdvancedBrickPattern, alignment: AdvancedBrickAlignment, cancel_check=None):
    """Append closed, overlapping brick shells while preserving source STL triangles."""
    base = mesh.triangulate().clean()
    base_regions = _base_regions(base)
    _validate_source_selection(base_regions, selected_ids)
    selected = selected_surface_mesh(base, selected_ids)
    raise_if_task_cancelled(cancel_check)
    if pattern.kind == "brick":
        bricks = _relief_shell_mesh(selected, pattern, alignment)
    else:
        from services.texture.architectural_surface import build_architectural_shells
        bricks = build_architectural_shells(selected, pattern, alignment, cancel_check)
    if not bricks.n_cells:
        raise ValueError("No bricks intersect the selected surface.")
    base.cell_data[ADVANCED_BRICK_REGION_ARRAY] = base_regions
    bricks.cell_data[ADVANCED_BRICK_REGION_ARRAY] = np.full(bricks.n_cells, ADVANCED_BRICK_REGION_RELIEF, dtype=np.uint8)
    return base.merge(bricks, merge_points=False)


def _base_regions(mesh):
    """Keep prior relief cells marked as non-source geometry."""
    if ADVANCED_BRICK_REGION_ARRAY in mesh.cell_data:
        return np.asarray(mesh.cell_data[ADVANCED_BRICK_REGION_ARRAY], dtype=np.uint8).copy()
    return np.full(mesh.n_cells, ADVANCED_BRICK_REGION_BASE, dtype=np.uint8)


def _validate_source_selection(regions, selected_ids: set[int]) -> None:
    """Reject selections containing relief shells from an earlier brick apply."""
    invalid = [cell_id for cell_id in selected_ids if cell_id < 0 or cell_id >= len(regions) or regions[cell_id] != ADVANCED_BRICK_REGION_BASE]
    if invalid:
        raise ValueError("Select only uncovered source faces; existing brick shells cannot receive another brick pattern.")


def _relief_shell_mesh(selected, pattern, alignment):
    """Clip a full brick grid to the selected wall and close every retained part."""
    proxy = build_surface_following_proxy(selected, pattern, alignment)
    return _closed_surface_shell(proxy, alignment, pattern.relief_mm)


def _closed_surface_shell(surface, alignment, relief_mm):
    """Close an offset surface with an embedded bottom and boundary walls."""
    top = _clean_surface_triangles(surface)
    if not top.n_cells:
        return pv.PolyData()
    normals = _outward_point_normals(top, alignment)
    bottom = top.points - normals * (relief_mm * (1.0 + BRICK_BASE_OVERLAP_RATIO))
    faces = np.asarray(top.faces).reshape(-1, 4)[:, 1:]
    points = np.vstack((top.points, bottom))
    return pv.PolyData(points, _closed_shell_faces(faces, top.n_points))


def _clean_surface_triangles(surface):
    """Remove clipping-generated duplicate and zero-area surface triangles."""
    cleaned = surface.triangulate().clean()
    faces = np.asarray(cleaned.faces).reshape(-1, 4)[:, 1:]
    faces = faces[_nondegenerate_face_mask(cleaned.points, faces)]
    _unique, first = np.unique(np.sort(faces, axis=1), axis=0, return_index=True)
    faces = faces[np.sort(first)]
    packed = np.column_stack((np.full(len(faces), 3, dtype=int), faces)).reshape(-1)
    return pv.PolyData(cleaned.points, packed).clean()


def _nondegenerate_face_mask(points, faces):
    """Return triangles with a measurable geometric area."""
    first = points[faces[:, 1]] - points[faces[:, 0]]
    second = points[faces[:, 2]] - points[faces[:, 0]]
    doubled_area = np.linalg.norm(np.cross(first, second), axis=1)
    return doubled_area > DEGENERATE_TRIANGLE_AREA_TOLERANCE


def _outward_point_normals(surface, alignment):
    """Return consistently oriented point normals for the selected wall."""
    normalized = surface.compute_normals(point_normals=True, cell_normals=False, consistent_normals=True, inplace=False)
    normals = np.asarray(normalized.point_data["Normals"], dtype=float)
    reference = alignment.frame_for(surface)[0]
    return -normals if float(np.mean(normals @ reference)) < 0.0 else normals


def _closed_shell_faces(top_faces, point_count):
    """Return top, reversed bottom, and boundary-wall triangles."""
    bottom_faces = top_faces[:, ::-1] + point_count
    boundary_edges = _boundary_edges(top_faces)
    side_faces = np.asarray(
        [(a, b, b + point_count) for a, b in boundary_edges]
        + [(a, b + point_count, a + point_count) for a, b in boundary_edges],
        dtype=int,
    ).reshape(-1, 3)
    triangles = np.vstack((top_faces, bottom_faces, side_faces))
    return np.column_stack((np.full(len(triangles), 3, dtype=int), triangles)).reshape(-1)


def _boundary_edges(faces):
    """Return oriented triangle edges used by only one surface cell."""
    directed = np.vstack((faces[:, (0, 1)], faces[:, (1, 2)], faces[:, (2, 0)]))
    keys = np.sort(directed, axis=1)
    _unique, first, counts = np.unique(keys, axis=0, return_index=True, return_counts=True)
    return directed[first[counts == 1]]
