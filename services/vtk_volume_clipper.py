"""Exact VTK image-to-tetra clipping infrastructure."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from services.model_service_fields import GenerationCancelledError
from services.signed_field_volume_geometry import signed_field_grid_spacing
from services.signed_field_volume_input import SignedFieldVolumeInput
from services.solid_volume_constants import (
    SIGNED_FIELD_ISO_VALUE,
    SIGNED_FIELD_SCALAR_NAME,
)
from services.vtk_filter_progress import VtkFilterProgressObserver


def clip_signed_field_volume(
    input_data: SignedFieldVolumeInput,
    cancel_check: Callable[[], bool] | None = None,
    progress_reporter: Callable[[float], None] | None = None,
) -> Any:
    """Clip one image grid directly into compatible tetrahedra."""
    import pyvista as pv
    import vtk

    clipper = _volume_clipper(vtk, _vtk_image(vtk, input_data))
    observer = VtkFilterProgressObserver(cancel_check, progress_reporter)
    clipper.AddObserver(vtk.vtkCommand.ProgressEvent, observer)
    clipper.Update()
    _raise_after_update(cancel_check, observer)
    return pv.wrap(clipper.GetOutput())


def _vtk_image(vtk: Any, input_data: SignedFieldVolumeInput) -> Any:
    from vtkmodules.util.numpy_support import numpy_to_vtk

    field = np.asarray(input_data.signed_field, dtype=np.float32)
    image = vtk.vtkImageData()
    spacing = signed_field_grid_spacing(input_data)
    _configure_image_geometry(image, input_data, spacing)
    image.GetPointData().SetScalars(_vtk_scalars(field, numpy_to_vtk))
    return image


def _configure_image_geometry(
    image: Any,
    input_data: SignedFieldVolumeInput,
    spacing: tuple[float, float, float],
) -> None:
    if input_data.point_extent is None:
        image.SetDimensions(*input_data.signed_field.shape)
        image.SetOrigin(*input_data.grid_min)
    else:
        image.SetExtent(*input_data.point_extent)
        image.SetOrigin(*_global_origin(input_data, spacing))
    image.SetSpacing(*spacing)


def _global_origin(
    input_data: SignedFieldVolumeInput,
    spacing: tuple[float, float, float],
) -> tuple[float, float, float]:
    extent = input_data.point_extent or (0, 0, 0, 0, 0, 0)
    starts = (extent[0], extent[2], extent[4])
    return tuple(
        float(input_data.grid_min[index]) - starts[index] * spacing[index]
        for index in range(3)
    )


def _vtk_scalars(field: np.ndarray, converter: Any) -> Any:
    scalars = converter(field.ravel(order="F"), deep=True)
    scalars.SetName(SIGNED_FIELD_SCALAR_NAME)
    return scalars


def _volume_clipper(vtk: Any, image: Any) -> Any:
    clipper = vtk.vtkClipVolume()
    clipper.SetInputData(image)
    clipper.SetValue(SIGNED_FIELD_ISO_VALUE)
    clipper.InsideOutOn()
    clipper.Mixed3DCellGenerationOff()
    clipper.GenerateClippedOutputOff()
    return clipper


def _raise_after_update(
    cancel_check: Callable[[], bool] | None,
    observer: VtkFilterProgressObserver,
) -> None:
    if observer.cancelled or (cancel_check is not None and cancel_check()):
        raise GenerationCancelledError("Model generation cancelled.")
