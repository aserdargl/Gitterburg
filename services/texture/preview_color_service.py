"""Distinct surface colors for Texture Studio previews."""

from __future__ import annotations

import numpy as np

from constants import TEXTURE_PREVIEW_SURFACE_COLOR
from services.result import Result


TEXTURE_PREVIEW_COLOR_ARRAY = "gitterburgTexturePreviewColor"


def configure_texture_preview_colors(actor, selected_faces) -> Result:
    """Color processed cells differently from the untouched body."""
    try:
        mapper = actor.GetMapper()
        colors = _preview_colors(actor, mapper.GetInput().GetNumberOfCells(), selected_faces)
        _replace_color_array(mapper, colors)
        _enable_direct_cell_colors(mapper)
        return Result.ok(True)
    except (AttributeError, RuntimeError, ValueError) as error:
        return Result.fail(str(error))


def clear_texture_preview_colors(actor) -> Result:
    """Remove preview-only colors and restore material coloring."""
    try:
        mapper = actor.GetMapper()
        mapper.GetInput().GetCellData().RemoveArray(TEXTURE_PREVIEW_COLOR_ARRAY)
        mapper.ScalarVisibilityOff()
        mapper.Modified()
        return Result.ok(True)
    except (AttributeError, RuntimeError, ValueError) as error:
        return Result.fail(str(error))


def _preview_colors(actor, cell_count: int, selected_faces) -> np.ndarray:
    body = np.rint(np.asarray(actor.GetProperty().GetColor()) * 255.0).astype(np.uint8)
    colors = np.tile(body, (cell_count, 1))
    selected = [int(index) for index in selected_faces if 0 <= int(index) < cell_count]
    colors[selected] = _hex_rgb(TEXTURE_PREVIEW_SURFACE_COLOR)
    return colors


def _replace_color_array(mapper, colors: np.ndarray) -> None:
    from vtk.util.numpy_support import numpy_to_vtk

    array = numpy_to_vtk(colors, deep=True)
    array.SetName(TEXTURE_PREVIEW_COLOR_ARRAY)
    cell_data = mapper.GetInput().GetCellData()
    cell_data.RemoveArray(TEXTURE_PREVIEW_COLOR_ARRAY)
    cell_data.AddArray(array)
    mapper.GetInput().Modified()


def _enable_direct_cell_colors(mapper) -> None:
    mapper.SetScalarModeToUseCellFieldData()
    mapper.SelectColorArray(TEXTURE_PREVIEW_COLOR_ARRAY)
    mapper.SetColorModeToDirectScalars()
    mapper.ScalarVisibilityOn()
    mapper.Modified()


def _hex_rgb(color: str) -> np.ndarray:
    value = color.lstrip("#")
    return np.asarray([int(value[index:index + 2], 16) for index in (0, 2, 4)], dtype=np.uint8)

