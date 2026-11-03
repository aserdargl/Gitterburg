"""Regression coverage for selectable advanced brick viewport colors."""

from pathlib import Path

import numpy as np
import pyvista as pv
import vedo

from services.texture.advanced_brick_visual_constants import ADVANCED_BRICK_REGION_ARRAY
from ui_components.texture_brick_cell_colors import apply_texture_brick_cell_colors


ROOT = Path(__file__).resolve().parents[1]


def test_cell_color_helper_uses_brick_region_metadata() -> None:
    """Applied relief cells must use a distinct selectable color."""
    mesh = pv.Plane(i_resolution=1, j_resolution=1).triangulate()
    mesh.cell_data[ADVANCED_BRICK_REGION_ARRAY] = np.asarray([0, 1], dtype=np.uint8)
    actor_mesh = vedo.Mesh(mesh)

    assert apply_texture_brick_cell_colors(actor_mesh, mesh, "#3B5323", "#C2410C")
    assert actor_mesh.mapper.GetScalarVisibility() == 1


def test_advanced_pattern_owns_one_central_color_control() -> None:
    """The page, preview, and applied render must share one color source."""
    page = (ROOT / "ui_components" / "texture_studio_mixin.py").read_text(encoding="utf-8")
    actions = (ROOT / "ui_components" / "main_window_geometry_project_mixin.py").read_text(encoding="utf-8")
    render = (ROOT / "ui_components" / "render_camera_scene_mixin.py").read_text(encoding="utf-8")

    from PySide6.QtWidgets import QApplication
    from types import SimpleNamespace
    from ui_components.texture_studio_mixin import TextureStudioPageMixin
    app = QApplication.instance() or QApplication([])
    calls = []
    builder = SimpleNamespace(app=SimpleNamespace(advanced_brick_color="#123456", choose_advanced_brick_color=lambda: calls.append("color")))
    button = TextureStudioPageMixin._advanced_brick_color_button(builder)
    button.click()
    assert calls == ["color"]
    assert "#123456" in button.styleSheet()
    button.close()
    app.processEvents()
    assert "def _register_pattern_inputs" in page
    from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin
    from unittest.mock import patch
    pattern = object()
    host = SimpleNamespace(_advanced_brick_definition=lambda: pattern, _brick_preview_color=lambda: "#123456")
    with patch("services.texture.advanced_brick_visual_texture.build_advanced_brick_visual_texture", return_value="image") as build:
        assert MainWindowGeometryProjectMixin._advanced_brick_preview_texture(host) == "image"
    build.assert_called_once_with(pattern, "#123456", None)
    assert callable(MainWindowGeometryProjectMixin.choose_advanced_brick_color)
    assert "self.current_mesh.cell_data[ADVANCED_BRICK_REGION_ARRAY] = regions" in actions
    assert "self._apply_texture_brick_colors" in render


def test_export_path_still_uses_geometry_arrays_only() -> None:
    """Viewport color metadata must not become an export-format requirement."""
    callbacks = (ROOT / "ui_components" / "geometry_background_callbacks_mixin.py").read_text(encoding="utf-8")

    export_block = callbacks.split("def _export_mesh_arrays", 1)[1].split("def _subdivide_texture_payload", 1)[0]
    assert "cell_data" not in export_block
