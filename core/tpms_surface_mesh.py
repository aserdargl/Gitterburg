"""Zero-thickness TPMS surface extraction."""

from __future__ import annotations

import numpy as np
import vtk
from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy
from core.generated_mesh_cleanup import clean_generated_mesh

from core.tpms_surface_mesh_constants import (
    TPMS_SURFACE_FACE_WIDTH,
    TPMS_SURFACE_ISO_LEVEL,
    TPMS_SURFACE_VERTEX_DIMENSIONS,
)


def extract_tpms_surface_mesh(
    surface_field: np.ndarray,
    boundary_field: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Extract the open F=0 manifold and clip it without boundary caps."""
    from core.surface_extraction_context import active_surface_extractor

    extractor = active_surface_extractor()
    if extractor is not None:
        return extractor(surface_field, real_x, real_y, real_z, boundary=boundary_field)
    surface_image = _field_image(surface_field, real_x, real_y, real_z)
    boundary_image = _field_image(boundary_field, real_x, real_y, real_z)
    surface = _zero_contour(surface_image)
    clipped = _clip_inside_boundary(surface, boundary_image)
    return _triangle_arrays(clipped)


def _field_image(
    field: np.ndarray, real_x: np.ndarray, real_y: np.ndarray, real_z: np.ndarray,
) -> vtk.vtkImageData:
    image = vtk.vtkImageData()
    image.SetDimensions(*field.shape)
    image.SetSpacing(*_grid_spacing(real_x, real_y, real_z))
    image.SetOrigin(float(real_x.flat[0]), float(real_y.flat[0]), float(real_z.flat[0]))
    values = numpy_to_vtk(np.asarray(field, dtype=np.float32).ravel(order="F"), deep=True)
    image.GetPointData().SetScalars(values)
    return image


def _grid_spacing(
    real_x: np.ndarray, real_y: np.ndarray, real_z: np.ndarray,
) -> tuple[float, float, float]:
    return (
        _axis_spacing(real_x, 0),
        _axis_spacing(real_y, 1),
        _axis_spacing(real_z, 2),
    )


def _axis_spacing(grid: np.ndarray, axis: int) -> float:
    if grid.shape[axis] < 2:
        return 1.0
    first = [0, 0, 0]
    second = [0, 0, 0]
    second[axis] = 1
    return float(grid[tuple(second)] - grid[tuple(first)])


def _zero_contour(image: vtk.vtkImageData) -> vtk.vtkPolyData:
    extractor = vtk.vtkFlyingEdges3D()
    extractor.SetInputData(image)
    extractor.SetValue(0, TPMS_SURFACE_ISO_LEVEL)
    extractor.ComputeNormalsOff()
    extractor.ComputeGradientsOff()
    extractor.Update()
    return extractor.GetOutput()


def _clip_inside_boundary(
    surface: vtk.vtkPolyData, boundary_image: vtk.vtkImageData,
) -> vtk.vtkPolyData:
    boundary = vtk.vtkImplicitVolume()
    boundary.SetVolume(boundary_image)
    clipper = vtk.vtkClipPolyData()
    clipper.SetInputData(surface)
    clipper.SetClipFunction(boundary)
    clipper.SetValue(TPMS_SURFACE_ISO_LEVEL)
    clipper.InsideOutOn()
    clipper.Update()
    return _triangulated(clipper.GetOutput())


def _triangulated(surface: vtk.vtkPolyData) -> vtk.vtkPolyData:
    triangles = vtk.vtkTriangleFilter()
    triangles.SetInputData(surface)
    triangles.Update()
    return triangles.GetOutput()


def _triangle_arrays(surface: vtk.vtkPolyData) -> tuple[np.ndarray, np.ndarray]:
    if surface.GetNumberOfPoints() == 0 or surface.GetNumberOfPolys() == 0:
        return _empty_mesh()
    vertices = vtk_to_numpy(surface.GetPoints().GetData()).astype(np.float32, copy=False)
    legacy_faces = vtk.vtkIdTypeArray()
    surface.GetPolys().ExportLegacyFormat(legacy_faces)
    faces = vtk_to_numpy(legacy_faces).reshape(-1, TPMS_SURFACE_FACE_WIDTH)[:, 1:]
    return clean_generated_mesh(vertices, faces.astype(np.int32, copy=False))


def _empty_mesh() -> tuple[np.ndarray, np.ndarray]:
    vertices = np.empty((0, TPMS_SURFACE_VERTEX_DIMENSIONS), dtype=np.float32)
    faces = np.empty((0, TPMS_SURFACE_VERTEX_DIMENSIONS), dtype=np.int32)
    return vertices, faces
