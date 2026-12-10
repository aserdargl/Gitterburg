"""The default viewport preserves geometry and offers no image effects."""

from unittest.mock import Mock, patch

from PySide6.QtWidgets import QPushButton
from source_behavior_fixtures import clean_widgets as _clean_widgets

clean_widgets = _clean_widgets
from source_slice_ui_fixtures import render_controls as _render_controls

render_controls = _render_controls


def test_main_viewport_keeps_image_enhancement_paths_removed():
    import vtk
    import vedo
    from ui_components.render_camera_scene_mixin import RenderCameraSceneMixin
    from ui_components.render_mesh_factory import create_render_mesh

    dataset = object()
    mesh = Mock()
    with patch.object(vedo, "Mesh", return_value=mesh) as factory:
        assert create_render_mesh(dataset, "#123456", 0.7) is mesh
    factory.assert_called_once_with(dataset, c="#123456", alpha=0.7)
    mesh.compute_normals.assert_not_called()
    actor = vtk.vtkActor()
    host = RenderCameraSceneMixin()
    host._style_main_mesh_actor(actor)
    assert actor.GetProperty().GetInterpolation() == vtk.VTK_FLAT


def test_viewport_initialization_does_not_enable_image_effects(monkeypatch):
    import vedo
    from ui_components import main_window_layout as module

    host = module.MainWindowLayoutMixin()
    host.preview_loading_label = Mock()
    host.preview_image_label = Mock()
    host.preview_container = object()
    host.preview_layout = Mock()
    host.selection_controller_factory = Mock()
    host._on_viewport_surface_changed = Mock()
    host._write_preview_viewport_error = Mock()
    host._clear_failed_preview_viewport = Mock()
    host._viewport_perspective = False
    host._three_viewport = None
    host.perspective_button = Mock()
    host.right_preview_stack = Mock()
    host.geometry_preview_panel = Mock()
    host.view_cube = Mock()
    widget, plotter, vtk = Mock(), Mock(), Mock()
    monkeypatch.setattr("ui_components.cursor_zoom_vtk_interactor.CursorZoomVTKInteractor", Mock(return_value=widget))
    monkeypatch.setattr("ui_components.corner_axes_interaction.CornerAxesInteraction", Mock())
    monkeypatch.setattr(module, "ScalarBarInteractionFilter", Mock())
    monkeypatch.setattr(module, "OriginReferenceScene", Mock())
    monkeypatch.setattr(vedo, "Plotter", Mock(return_value=plotter))
    monkeypatch.setitem(__import__("sys").modules, "vtk", vtk)
    host._initialize_preview_viewport()
    host._write_preview_viewport_error.assert_not_called()
    host._clear_failed_preview_viewport.assert_not_called()
    plotter.render.assert_called_once()
    widget.GetRenderWindow.return_value.SetMultiSamples.assert_not_called()
    plotter.renderer.SetUseFXAA.assert_not_called()
    plotter.renderer.UseFXAAOn.assert_not_called()


def test_render_settings_cannot_restore_smoothing_or_ambient_occlusion(render_controls):
    controls, owner = render_controls
    labels = {button.text() for button in controls.findChildren(QPushButton)}
    assert not labels.intersection({"Smooth", "AO"})
    assert not hasattr(controls, "_setup_render_passes")


def test_mesh_quality_controls_remain_available():
    from services.model_generation_settings import resolve_generation_resolution
    from ui_components.main_window_mode_state_mixin import MainWindowModeStateMixin

    host = MainWindowModeStateMixin()
    host.mesh_quality_min_points, host.mesh_quality_mid_points, host.mesh_quality_max_points = 8, 24, 64
    assert [host.mesh_percent_to_points(percent) for percent in (0, 50, 100)] == [8, 24, 64]
    assert [host.mesh_points_to_percent(points) for points in (8, 24, 64)] == [0, 50, 100]
    settings = resolve_generation_resolution({"mesh": 0.25}, None, None, False)
    assert settings.mesh_spacing_mm == 0.25
