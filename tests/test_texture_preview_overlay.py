"""Regression tests for Pattern-style Texture preview overlays."""

from pathlib import Path

import pyvista as pv
import vtk

from constants import TEXTURE_PREVIEW_SURFACE_COLOR
from services.texture.preview_color_service import (
    TEXTURE_PREVIEW_COLOR_ARRAY,
    clear_texture_preview_colors,
    configure_texture_preview_colors,
)


ROOT = Path(__file__).resolve().parents[1]


def test_texture_preview_colors_only_the_processed_surface() -> None:
    """Preview colors must distinguish selected cells from the body."""
    mesh = pv.Plane(i_resolution=1, j_resolution=1).triangulate()
    actor = _actor_for(mesh)
    actor.GetProperty().SetColor(0.1, 0.2, 0.3)

    result = configure_texture_preview_colors(actor, {0})

    colors = actor.GetMapper().GetInput().GetCellData().GetArray(TEXTURE_PREVIEW_COLOR_ARRAY)
    assert result.is_success
    assert colors.GetTuple3(0) == _hex_rgb(TEXTURE_PREVIEW_SURFACE_COLOR)
    assert colors.GetTuple3(1) == (26.0, 51.0, 76.0)


def test_texture_preview_color_does_not_survive_preview_restore() -> None:
    """Restoring an actor must remove the temporary preview color route."""
    actor = _actor_for(pv.Plane().triangulate())
    assert configure_texture_preview_colors(actor, {0}).is_success

    result = clear_texture_preview_colors(actor)

    colors = actor.GetMapper().GetInput().GetCellData().GetArray(TEXTURE_PREVIEW_COLOR_ARRAY)
    assert result.is_success
    assert colors is None
    assert actor.GetMapper().GetScalarVisibility() == 0


def test_removed_gpu_shader_route_cannot_return() -> None:
    from types import SimpleNamespace
    from unittest.mock import Mock
    from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin
    host = MainWindowGeometryProjectMixin()
    base_actor = _actor_for(pv.Plane().triangulate())
    host.current_mesh_actor = base_actor
    host.plotter = SimpleNamespace(add=Mock(), render=Mock(), remove=Mock())
    host.selection_controller = Mock()
    mesh = pv.Plane(i_resolution=1, j_resolution=1).triangulate()
    host.current_mesh = mesh
    host._show_texture_preview_overlay(mesh, {0}, highlight_processed_surface=True)
    overlay = host._texture_preview_overlay
    assert overlay is not None
    assert overlay.actor.GetPickable() == 0
    assert overlay.actor.GetMapper().GetScalarVisibility()
    assert base_actor.GetVisibility() == 0
    assert host.current_mesh is mesh
    host.plotter.add.assert_called_once_with(overlay)
    host.plotter.render.assert_called_with()
    assert not (ROOT / "ui_components" / "texture_gpu_preview_mixin.py").exists()
    assert not (ROOT / "services" / "texture" / "gpu_preview_service.py").exists()


def _actor_for(mesh):
    mapper = vtk.vtkOpenGLPolyDataMapper()
    mapper.SetInputData(mesh)
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    return actor


def _hex_rgb(color: str) -> tuple[float, float, float]:
    value = color.lstrip("#")
    return tuple(float(int(value[index:index + 2], 16)) for index in (0, 2, 4))

