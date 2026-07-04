from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from services.result import Result
from services.solid_volume_constants import (
    SIGNED_FIELD_ISO_VALUE,
    SIGNED_FIELD_MIN_AXIS_POINTS,
    SIGNED_FIELD_SCALAR_NAME,
    SOLID_VOLUME_EMPTY_MESSAGE,
    SOLID_VOLUME_INVALID_BOUNDS_MESSAGE,
    SOLID_VOLUME_INVALID_FIELD_MESSAGE,
    SOLID_VOLUME_NON_TETRA_MESSAGE,
    VTK_TETRA_CELL_TYPE,
)


@dataclass(frozen=True)
class SignedFieldVolumeInput:
    """Scalar material field and its physical grid bounds."""

    signed_field: np.ndarray
    grid_min: tuple[float, float, float]
    grid_max: tuple[float, float, float]


def tetrahedralize_signed_field(input_data: SignedFieldVolumeInput) -> Result[Any]:
    """Create a pore-preserving tetrahedral volume mesh from a signed field."""
    validation_error = _validation_error(input_data)
    if validation_error:
        return Result.fail(validation_error)
    try:
        mesh = _tetrahedral_mesh(input_data)
    except Exception as exc:
        return Result.fail(f"Solid mesh preparation failed: {exc}")
    return _validated_mesh_result(mesh)


def _validation_error(input_data: SignedFieldVolumeInput) -> str | None:
    field = np.asarray(input_data.signed_field)
    if field.ndim != 3 or min(field.shape) < SIGNED_FIELD_MIN_AXIS_POINTS:
        return SOLID_VOLUME_INVALID_FIELD_MESSAGE
    if not np.isfinite(field).all():
        return SOLID_VOLUME_INVALID_FIELD_MESSAGE
    if not np.any(field <= SIGNED_FIELD_ISO_VALUE):
        return SOLID_VOLUME_EMPTY_MESSAGE
    return _bounds_error(input_data)


def _bounds_error(input_data: SignedFieldVolumeInput) -> str | None:
    lower = np.asarray(input_data.grid_min, dtype=float).reshape(-1)
    upper = np.asarray(input_data.grid_max, dtype=float).reshape(-1)
    if lower.size != 3 or upper.size != 3:
        return SOLID_VOLUME_INVALID_BOUNDS_MESSAGE
    if not np.isfinite(lower).all() or not np.isfinite(upper).all():
        return SOLID_VOLUME_INVALID_BOUNDS_MESSAGE
    return None if np.all(upper > lower) else SOLID_VOLUME_INVALID_BOUNDS_MESSAGE


def _tetrahedral_mesh(input_data: SignedFieldVolumeInput) -> Any:
    import pyvista as pv
    import vtk

    image = _vtk_image(input_data)
    clipper = _inside_clipper(vtk, image)
    tetrahedralizer = _tetrahedralizer(vtk, clipper)
    return pv.wrap(tetrahedralizer.GetOutput())


def _vtk_image(input_data: SignedFieldVolumeInput) -> Any:
    import vtk
    from vtkmodules.util.numpy_support import numpy_to_vtk

    field = np.asarray(input_data.signed_field, dtype=np.float32)
    image = vtk.vtkImageData()
    image.SetDimensions(*field.shape)
    image.SetOrigin(*input_data.grid_min)
    image.SetSpacing(*_grid_spacing(input_data))
    image.GetPointData().SetScalars(_vtk_scalars(field, numpy_to_vtk))
    return image


def _grid_spacing(input_data: SignedFieldVolumeInput) -> tuple[float, float, float]:
    shape = np.asarray(input_data.signed_field.shape, dtype=float)
    lower = np.asarray(input_data.grid_min, dtype=float)
    upper = np.asarray(input_data.grid_max, dtype=float)
    values = (upper - lower) / (shape - 1.0)
    return (float(values[0]), float(values[1]), float(values[2]))


def _vtk_scalars(field: np.ndarray, converter: Any) -> Any:
    scalars = converter(field.ravel(order="F"), deep=True)
    scalars.SetName(SIGNED_FIELD_SCALAR_NAME)
    return scalars


def _inside_clipper(vtk: Any, image: Any) -> Any:
    clipper = vtk.vtkClipDataSet()
    clipper.SetInputData(image)
    clipper.SetValue(SIGNED_FIELD_ISO_VALUE)
    clipper.InsideOutOn()
    clipper.Update()
    return clipper


def _tetrahedralizer(vtk: Any, clipper: Any) -> Any:
    tetrahedralizer = vtk.vtkDataSetTriangleFilter()
    tetrahedralizer.SetInputConnection(clipper.GetOutputPort())
    tetrahedralizer.TetrahedraOnlyOn()
    tetrahedralizer.Update()
    return tetrahedralizer


def _validated_mesh_result(mesh: Any) -> Result[Any]:
    if int(getattr(mesh, "n_cells", 0) or 0) <= 0:
        return Result.fail(SOLID_VOLUME_EMPTY_MESSAGE)
    cell_types = np.asarray(getattr(mesh, "celltypes", []), dtype=np.int32)
    if cell_types.size == 0 or np.any(cell_types != VTK_TETRA_CELL_TYPE):
        return Result.fail(SOLID_VOLUME_NON_TETRA_MESSAGE)
    return Result.ok(mesh)

