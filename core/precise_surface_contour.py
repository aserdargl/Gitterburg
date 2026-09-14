"""Extract image contours with double-precision geometry before interpolation."""

import numpy as np
import vtk
from vtkmodules.util.numpy_support import vtk_to_numpy
from core.mesh_extraction_constants import SURFACE_CONTOUR_LEVEL, SURFACE_TRIANGLE_WIDTH


def precise_contour_mesh(image: vtk.vtkImageData) -> tuple[np.ndarray, np.ndarray]:
    """Contour a structured point set to avoid the image fast path's float points."""
    points = vtk.vtkImageDataToPointSet()
    points.SetInputData(image)
    points.Update()
    contour = vtk.vtkContourFilter()
    contour.SetInputData(points.GetOutput())
    contour.SetOutputPointsPrecision(vtk.vtkAlgorithm.DOUBLE_PRECISION)
    contour.SetValue(0, SURFACE_CONTOUR_LEVEL)
    contour.ComputeNormalsOff()
    contour.ComputeGradientsOff()
    contour.ComputeScalarsOff()
    contour.Update()
    return _contour_arrays(contour.GetOutput())


def _contour_arrays(poly):
    if not poly.GetNumberOfPoints():
        return np.empty((0, SURFACE_TRIANGLE_WIDTH), np.float64), np.empty((0, SURFACE_TRIANGLE_WIDTH), np.int32)
    vertices = vtk_to_numpy(poly.GetPoints().GetData())
    faces = vtk_to_numpy(poly.GetPolys().GetConnectivityArray()).reshape(-1, SURFACE_TRIANGLE_WIDTH)
    return vertices, faces.astype(np.int32, copy=False)
