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

    assert 'self._add_advanced_brick_row(layout, "Brick Color", controls["color_btn"])' in page
    assert "def _register_pattern_inputs" in page
    assert "def choose_advanced_brick_color" in actions
    assert "build_advanced_brick_visual_texture" in actions
    assert "self.current_mesh.cell_data[ADVANCED_BRICK_REGION_ARRAY] = regions" in actions
    assert "self._apply_texture_brick_colors" in render


def test_export_path_still_uses_geometry_arrays_only() -> None:
    """Viewport color metadata must not become an export-format requirement."""
    callbacks = (ROOT / "ui_components" / "geometry_background_callbacks_mixin.py").read_text(encoding="utf-8")

    export_block = callbacks.split("def _export_mesh_arrays", 1)[1].split("def _subdivide_texture_payload", 1)[0]
    assert "cell_data" not in export_block
