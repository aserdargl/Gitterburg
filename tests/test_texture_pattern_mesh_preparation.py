"""Pattern controls and worker payloads without a native render window."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import numpy as np
import pyvista as pv
from PySide6.QtWidgets import QLabel, QPushButton
from source_behavior_fixtures import texture_page_factory as texture_page_factory
from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin

ROOT = Path(__file__).resolve().parents[1]

def test_texture_studio_keeps_mesh_preparation_controls(texture_page_factory):
    calls = []
    window, page = texture_page_factory(callbacks={"apply_selected_surface_remesh": calls.append})
    assert window.inputs["Texture Studio_mesh_size"].value() > 0
    window.inputs["Texture Studio_generate_mesh_btn"].click()
    assert calls == ["Texture Studio"]

def test_obsolete_tile_generation_cannot_return(texture_page_factory):
    window, page = texture_page_factory()
    labels = {button.text() for button in page.findChildren(QPushButton)}
    assert "Generate Tiles" not in labels
    assert not hasattr(window, "apply_selected_surface_tiles")

def test_advanced_mesh_work_uses_array_payloads_across_qt_threads():
    mesh = pv.Plane(i_resolution=1, j_resolution=1).triangulate()
    payload = MainWindowGeometryProjectMixin._texture_mesh_payload(mesh)
    assert all(isinstance(array, np.ndarray) for array in payload)
    assert not np.shares_memory(payload[0], mesh.points)
    assert not np.shares_memory(payload[1], mesh.faces)
    restored = MainWindowGeometryProjectMixin._texture_mesh_from_payload(payload)
    np.testing.assert_array_equal(restored.points, mesh.points)
    np.testing.assert_array_equal(restored.faces, mesh.faces)

def test_pattern_is_an_independent_page_without_redundant_mesh_stage(texture_page_factory):
    window, page = texture_page_factory("Pattern")
    _register_commands(window)
    assert window.current_mode == "Pattern"
    assert "Pattern_mesh_size" not in window.inputs
    assert "Pattern_generate_mesh_btn" not in window.inputs
    assert window.inputs["Pattern_apply_btn"] is window.sticky_generate_btn
    assert window.inputs["Pattern_preview_btn"] is window.sticky_preview_btn

def test_adaptive_mesh_generation_runs_in_the_shared_background_runner():
    host = MainWindowGeometryProjectMixin()
    host.current_mesh = pv.Plane(i_resolution=1, j_resolution=1).triangulate()
    host.selection_controller = SimpleNamespace(selected_face_indices={0})
    button = object()
    host.inputs = {"Texture Studio_mesh_size": SimpleNamespace(value=lambda: 0.25), "Texture Studio_generate_mesh_btn": button}
    host._start_background_task = Mock()
    host._remesh_selected_surface_payload = Mock(return_value="remeshed")
    host._apply_selected_surface_remesh = Mock()
    host.apply_selected_surface_remesh()
    host._remesh_selected_surface_payload.assert_not_called()
    args = host._start_background_task.call_args.args
    assert args[0:2] == ("texture-remesh-Texture Studio", "Generating adaptive mesh...")
    assert args[2]() == "remeshed"
    assert host._remesh_selected_surface_payload.call_args.args[1:] == ({0}, 0.25)
    args[3]("result")
    assert host._apply_selected_surface_remesh.call_args.args[0] == "result"
    assert args[-1] == (button,)

def test_advanced_pattern_separates_visual_preview_from_stl_apply(texture_page_factory, monkeypatch):
    window, page = texture_page_factory("Pattern")
    _register_commands(window)
    assert window.pattern_alignment_group.accessibleName() == "Pattern Direction"
    assert window.sticky_preview_btn is not window.sticky_generate_btn
    labels = {label.text() for label in page.findChildren(QLabel)}
    buttons = {button.text() for button in page.findChildren(QPushButton)}
    assert "Local angle" in labels
    assert not {"Global axis", "Grid axes"}.intersection(labels)
    assert not {"Bake Solid", "Set Start Edge", "Set Start Point", "Set Origin"}.intersection(buttons)
    monkeypatch.setattr("ui_components.texture_coating_controls.pattern_uses_coating", lambda _: False)
    task = Mock(return_value=True)
    worker = Mock(return_value="applied")
    host = SimpleNamespace(
        selection_controller=SimpleNamespace(selected_face_indices={0}), current_mesh=pv.Plane().triangulate(),
        inputs={}, _advanced_brick_definition=lambda: "pattern", _advanced_brick_alignment_definition=lambda: "alignment",
        _texture_mesh_payload=lambda _: "payload", _start_background_task=task,
        _apply_advanced_brick_payload=worker, _commit_advanced_brick_pattern=Mock(), _handle_advanced_brick_apply_failed=Mock(),
    )
    MainWindowGeometryProjectMixin.apply_advanced_brick_pattern(host)
    assert task.call_args.args[0] == "advanced-brick-apply"
    assert task.call_args.kwargs["cancellable"] is True
    def cancel():
        return False
    assert task.call_args.args[2](cancel) == "applied"
    worker.assert_called_once_with("payload", {0}, "pattern", cancel, "alignment")

def test_visual_preview_uses_surface_patches_instead_of_new_brick_topology(monkeypatch):
    mesh = pv.Plane().triangulate()
    payload = MainWindowGeometryProjectMixin._texture_mesh_payload(mesh)
    build = Mock(return_value="patches")
    monkeypatch.setattr("services.texture.advanced_brick_visual_preview.build_advanced_brick_visual_patches", build)
    assert MainWindowGeometryProjectMixin._build_advanced_brick_preview(payload, {0}, "pattern", "alignment") == "patches"
    np.testing.assert_array_equal(build.call_args.args[0].points, mesh.points)
    assert build.call_args.args[1:] == ({0}, "pattern", "alignment")

def test_selected_surface_replaces_viewport_and_global_plane_alignment(texture_page_factory):
    from services.texture.surface_style_catalog import TEXTURE_PATTERN_PREFIX
    from services.texture.advanced_brick_pattern_definition import rotated_advanced_brick_angle
    from types import MethodType
    window, page = texture_page_factory("Pattern")
    preview = window.preview_texture_operation
    window.status = Mock()
    window.rotate_advanced_brick_angle_quarter_turn = MethodType(MainWindowGeometryProjectMixin.rotate_advanced_brick_angle_quarter_turn, window)
    angle = window.inputs[f"{TEXTURE_PATTERN_PREFIX}_grid_angle"]
    from services.texture.architectural_patterns import ARCHITECTURAL_LABELS
    window.inputs["Pattern_coating_shape"].setCurrentText(next(iter(ARCHITECTURAL_LABELS.values())))
    assert window.pattern_alignment_group.isEnabled()
    initial = angle.value()
    for key, direction in (("rotate_plus_90_btn", 1), ("rotate_minus_90_btn", -1)):
        before = angle.value()
        window.inputs[f"{TEXTURE_PATTERN_PREFIX}_{key}"].click()
        assert angle.value() == rotated_advanced_brick_angle(before, direction)
    assert angle.value() == initial
    preview.assert_not_called()
    for removed in ("set_advanced_brick_plane", "capture_advanced_brick_start_edge", "capture_advanced_brick_start_point", "begin_point_capture"):
        assert not hasattr(window, removed)


def test_visual_preview_textures_existing_surface_triangles() -> None:
    """Preview must texture selected triangles instead of generated brick cells."""
    import numpy as np
    import pyvista as pv
    from types import SimpleNamespace
    from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin
    surface = pv.Plane(i_resolution=1, j_resolution=1).triangulate()
    patch = SimpleNamespace(surface=surface, texture_coordinates=surface.points[:, :2], texture_bounds=None)
    overlay = MainWindowGeometryProjectMixin._create_brick_texture_overlay(patch, np.zeros((4, 4, 3), dtype=np.uint8))
    assert overlay.ncells == surface.n_cells
    np.testing.assert_allclose(overlay.vertices, surface.points)
    assert overlay.actor.GetPickable() == 0
    assert overlay.actor.GetTexture() is not None

def test_obsolete_brick_proxy_module_cannot_return() -> None:
    """The geometry-producing preview source must remain deleted."""
    assert not (ROOT / "services" / "texture" / "advanced_brick_proxy.py").exists()


def _register_commands(owner):
    from ui_components.texture_actions_dock import register_texture_action_buttons
    owner.sticky_preview_btn = QPushButton("P", owner)
    owner.sticky_generate_btn = QPushButton("Apply", owner)
    owner.sticky_output_btn = QPushButton("Output", owner)
    register_texture_action_buttons(owner)
