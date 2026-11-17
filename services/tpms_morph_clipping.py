"""Close Morph sheets with planar caps and unshifted boundary contours."""

import numpy as np

from core.generated_mesh_cleanup import clean_generated_mesh
from core.mesh_vertex_indexing import weld_exact_mesh_vertices


def extract_morph_sheet(signed, real_x, real_y, real_z):
    """Use identical double-precision contouring for whole grids and bricks."""
    from core.analysis import _contour_buffer, _partition_image, _grid_spacing
    from core.precise_surface_contour import precise_contour_mesh

    coordinates = (real_x, real_y, real_z)
    padding = ((1, 1),) * 3
    image = _partition_image(_contour_buffer(signed, padding), coordinates,
                             padding, _grid_spacing(coordinates))
    return clean_generated_mesh(*precise_contour_mesh(image))


def clip_morph_mesh(vertices, faces, dimensions):
    """Flatten exterior cap vertices onto the exact specimen boundary.

    Boundary samples retain the sheet field, so the rim is interpolated on
    the boundary plane. Only exterior samples seal the sheet. Collapsing that
    exterior layer keeps the grid triangulation shared by neighboring bricks.
    """
    # Collapse numerical duplicates around exact grid/plane intersections.
    # This is below the application's geometric validation tolerance.
    vertices = np.round(np.clip(vertices, 0., dimensions), 7)
    vertices, faces = weld_exact_mesh_vertices(vertices, faces)
    return clean_generated_mesh(vertices, faces)
