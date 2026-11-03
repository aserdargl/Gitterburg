"""Regression coverage for Texture Pattern mesh preparation."""

from pathlib import Path
from test_bottom_workbench_layout import window as window


ROOT = Path(__file__).resolve().parents[1]
PAGE_SOURCE = (ROOT / "ui_components" / "texture_studio_mixin.py").read_text(encoding="utf-8")
ACTION_SOURCE = (ROOT / "ui_components" / "main_window_geometry_project_mixin.py").read_text(encoding="utf-8")
CALLBACK_SOURCE = (ROOT / "ui_components" / "geometry_background_callbacks_mixin.py").read_text(encoding="utf-8")


def test_texture_studio_keeps_mesh_preparation_controls() -> None:
    """Texture Studio retains its own geometric preparation controls."""
    assert 'size = self.inputs.get(f"{mode}_mesh_size")' in ACTION_SOURCE
    assert 'self.app.apply_selected_surface_remesh, mode' in PAGE_SOURCE


def test_obsolete_tile_generation_cannot_return() -> None:
    """Texture must not restore the disconnected Generate Tiles path."""
    assert "Generate Tiles" not in PAGE_SOURCE
    assert "apply_selected_surface_tiles" not in ACTION_SOURCE
    assert "surface_tiling" not in ACTION_SOURCE


def test_advanced_mesh_work_uses_array_payloads_across_qt_threads() -> None:
    """VTK meshes must be reconstructed in the worker instead of being shared."""
    assert 'def _texture_mesh_payload(mesh)' in ACTION_SOURCE
    assert 'def _texture_mesh_from_payload(payload)' in ACTION_SOURCE
    assert 'def _apply_advanced_brick_payload' in ACTION_SOURCE
    assert 'self._apply_advanced_brick_payload(payload' in ACTION_SOURCE


def test_pattern_is_an_independent_page_without_redundant_mesh_stage() -> None:
    """Pattern must remain separate and work directly on the selected source surface."""
    assert "def _create_pattern_page" in PAGE_SOURCE
    assert "TEXTURE_PATTERN_PREFIX" in PAGE_SOURCE
    assert 'PATTERN_MODE = "Pattern"' in (ROOT / "services" / "texture" / "surface_style_catalog.py").read_text(encoding="utf-8")
    assert "_advanced_brick_apply_source" not in ACTION_SOURCE
    assert 'prepare_advanced_brick_pattern' not in ACTION_SOURCE


def test_adaptive_mesh_generation_runs_in_the_shared_background_runner() -> None:
    """Mesh generation must not block the UI before pattern classification."""
    assert '"Generating adaptive mesh..."' in ACTION_SOURCE
    assert 'f"texture-remesh-{mode}"' in ACTION_SOURCE
    assert '"Adaptive mesh ready:' in ACTION_SOURCE
    assert '_show_generated_adaptive_mesh' not in ACTION_SOURCE


def test_advanced_pattern_separates_visual_preview_from_stl_apply(window, monkeypatch) -> None:
    """Preview must avoid brick topology while Apply uses the worker path."""
    window.switch_main_tab("texture")
    window.switch_sub_tab("Pattern")
    from PySide6.QtWidgets import QApplication
    QApplication.processEvents()
    assert window.inputs["Pattern_preview_btn"] is window.sticky_preview_btn
    assert window.inputs["Pattern_apply_btn"] is window.sticky_generate_btn
    assert window.sticky_preview_btn is not window.sticky_generate_btn
    assert '"Bake Solid"' not in PAGE_SOURCE
    assert window.sticky_generate_btn.receivers("2clicked(bool)") > 0
    assert window.pattern_alignment_group.accessibleName() == "Pattern Direction"
    assert '"Global axis"' not in PAGE_SOURCE
    assert "GLOBAL_REFERENCE_AXIS_OPTIONS" not in PAGE_SOURCE
    assert '"Local angle"' in PAGE_SOURCE
    assert "ADVANCED_BRICK_ROTATE_MINUS_BUTTON_TEXT" in PAGE_SOURCE
    assert "ADVANCED_BRICK_ROTATE_PLUS_BUTTON_TEXT" in PAGE_SOURCE
    assert "rotate_advanced_brick_angle_quarter_turn" in PAGE_SOURCE
    assert '"rotate_90_btn"' not in PAGE_SOURCE
    assert '"Set Start Edge"' not in PAGE_SOURCE
    assert '"Set Start Point"' not in PAGE_SOURCE
    assert '"start_mode"' not in PAGE_SOURCE
    assert '"Grid axes"' not in PAGE_SOURCE
    assert '"Set Origin"' not in PAGE_SOURCE
    assert 'control.valueChanged.connect(self.app.preview_advanced_brick_pattern)' not in PAGE_SOURCE
    assert 'build_advanced_brick_visual_patches' in CALLBACK_SOURCE
    assert 'build_advanced_brick_proxy' not in ACTION_SOURCE
    from types import SimpleNamespace
    from unittest.mock import Mock
    import pyvista as pv
    from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin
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


def test_selected_surface_replaces_viewport_and_global_plane_alignment() -> None:
    """The Pattern frame must not depend on picked points or global plane controls."""
    assert "set_advanced_brick_plane" not in ACTION_SOURCE
    assert "def set_advanced_brick_angle" in ACTION_SOURCE
    assert "def rotate_advanced_brick_angle_quarter_turn(self, direction: int)" in ACTION_SOURCE
    assert "capture_advanced_brick_start_edge" not in ACTION_SOURCE
    assert "capture_advanced_brick_start_point" not in ACTION_SOURCE
    assert "_advanced_brick_start_origin" not in ACTION_SOURCE
    assert "begin_point_capture" not in ACTION_SOURCE
