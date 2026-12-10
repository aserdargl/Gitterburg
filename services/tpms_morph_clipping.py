"""Close Morph sheets with planar caps and unshifted boundary contours."""

import numpy as np

from core.generated_mesh_cleanup import clean_generated_mesh
from core.mesh_vertex_indexing import weld_exact_mesh_vertices
from core.rust_backend import RustGridBackend


_BACKEND = RustGridBackend()
morph_mesh_operation = _BACKEND.morph_mesh_operation


def morph_mesh_arrays(vertices, faces):
    return np.ascontiguousarray(vertices, dtype=np.float64), np.ascontiguousarray(faces, dtype=np.int32)


def extract_morph_sheet(signed, real_x, real_y, real_z):
    """Use identical double-precision contouring for whole grids and bricks."""
    from core.analysis import _contour_buffer, _partition_image, _grid_spacing, _partition_origin

    coordinates = (real_x, real_y, real_z)
    padding = ((1, 1),) * 3
    spacing = _grid_spacing(coordinates)
    native = morph_mesh_operation("extract_morph_contour")
    if native is not None:
        return native(_contour_buffer(signed, padding, order="C"),
                      _partition_origin(coordinates, padding, spacing), spacing)

    from core.precise_surface_contour import precise_contour_mesh

    image = _partition_image(_contour_buffer(signed, padding), coordinates, padding, spacing)
    return clean_generated_mesh(*precise_contour_mesh(image))


def clip_morph_mesh(vertices, faces, dimensions):
    """Flatten exterior cap vertices onto the exact specimen boundary.

    Boundary samples retain the sheet field, so the rim is interpolated on
    the boundary plane. Only exterior samples seal the sheet. Collapsing that
    exterior layer keeps the grid triangulation shared by neighboring bricks.
    """
    # Collapse numerical duplicates around exact grid/plane intersections.
    # This is below the application's geometric validation tolerance.
    native = morph_mesh_operation("clip_morph_mesh")
    if native is not None:
        return native(*morph_mesh_arrays(vertices, faces), dimensions)
    vertices = np.round(np.clip(vertices, 0., dimensions), 7)
    vertices, faces = weld_exact_mesh_vertices(vertices, faces)
    return clean_generated_mesh(vertices, faces)


def crop_morph_partition(vertices, faces, axes, partition):
    if not len(faces) or partition.total == 1:
        return vertices, faces

    from services.partition_mesh_extractor import _crop_bounds, crop_partition_surface

    native = morph_mesh_operation("crop_morph_partition")
    if native is not None:
        bounds = tuple(values.tolist() for values in _crop_bounds(axes, partition))
        return native(*morph_mesh_arrays(vertices, faces), *bounds)
    return crop_partition_surface(vertices, faces, axes, partition)
