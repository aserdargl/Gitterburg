"""Build closed roof-tile and stone shells clipped to selected surfaces."""

import numpy as np
import pyvista as pv
from vtkmodules.vtkCommonDataModel import vtkPlane
from vtkmodules.vtkFiltersCore import vtkClipPolyData

from services.task_cancellation import raise_if_task_cancelled
from services.texture.advanced_brick_surface import _merge_surfaces, surface_frame
from services.texture.advanced_brick_surface_patches import planar_surface_patches
from services.texture.architectural_patterns import PROFILE_SUBDIVISIONS, architectural_tiles, tile_profile


def build_architectural_shells(selected, pattern, alignment, cancel_check=None):
    """Preserve holes and boundaries while adding individually closed motifs."""
    shells = []
    for patch in planar_surface_patches(selected):
        _normal, axis_u, axis_v, origin = surface_frame(patch, alignment)
        local = np.asarray(patch.points, dtype=float) - origin
        u, v = local @ axis_u, local @ axis_v
        for tile in architectural_tiles((u.min(), u.max(), v.min(), v.max()), pattern):
            raise_if_task_cancelled(cancel_check)
            clipped = _clip_footprint(patch, tile.outline, axis_u, axis_v, origin)
            if clipped.n_cells:
                shell = _tile_shell(clipped, tile, pattern, axis_u, axis_v, origin)
                if shell.n_cells:
                    shells.append(shell)
    return _merge_surfaces(shells)


def _clip_footprint(mesh, outline, axis_u, axis_v, origin):
    """Keep clipping in VTK; wrap once after all footprint planes."""
    clipped = mesh
    for start, end in zip(outline, np.roll(outline, -1, axis=0)):
        edge = end - start
        outward = edge[1] * axis_u - edge[0] * axis_v
        plane = vtkPlane()
        plane.SetNormal(outward / np.linalg.norm(outward))
        plane.SetOrigin(origin + start[0] * axis_u + start[1] * axis_v)
        clipper = vtkClipPolyData()
        clipper.SetInputData(clipped)
        clipper.SetClipFunction(plane)
        clipper.InsideOutOn()
        clipper.Update()
        clipped = clipper.GetOutput()
        if not clipped.GetNumberOfCells():
            break
    return pv.wrap(clipped).extract_surface(algorithm="dataset_surface").triangulate()


def _tile_shell(surface, tile, pattern, axis_u, axis_v, origin):
    from services.texture.advanced_brick_stl_applier import (
        BRICK_BASE_OVERLAP_RATIO, _clean_surface_triangles, _closed_shell_faces,
    )

    size = min(tile.bounds[1] - tile.bounds[0], pattern.height_mm) / PROFILE_SUBDIVISIONS
    surface = _clean_surface_triangles(surface)
    # Clipping can leave only edges or zero-area slivers at a motif boundary.
    if not surface.n_cells:
        return pv.PolyData()
    surface = surface.subdivide_adaptive(max_edge_len=size, max_n_passes=8)
    surface = surface.compute_normals(point_normals=True, cell_normals=False, inplace=False)
    points = np.asarray(surface.points, dtype=float)
    normals = np.asarray(surface.point_normals, dtype=float)
    local = points - origin
    height = tile_profile(local @ axis_u, local @ axis_v, tile, pattern.kind) * pattern.relief_mm
    top = points + normals * height[:, None]
    bottom = points - normals * pattern.relief_mm * BRICK_BASE_OVERLAP_RATIO
    triangles = np.asarray(surface.faces).reshape(-1, 4)[:, 1:]
    return pv.PolyData(np.vstack((top, bottom)), _closed_shell_faces(triangles, len(points)))
