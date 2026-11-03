"""Regression coverage for selectable advanced brick viewport colors."""


import numpy as np
import pyvista as pv
import vedo

from services.texture.advanced_brick_visual_constants import ADVANCED_BRICK_REGION_ARRAY
from ui_components.texture_brick_cell_colors import apply_texture_brick_cell_colors




def test_cell_color_helper_uses_brick_region_metadata() -> None:
    """Applied relief cells must use a distinct selectable color."""
    mesh = pv.Plane(i_resolution=1, j_resolution=1).triangulate()
    mesh.cell_data[ADVANCED_BRICK_REGION_ARRAY] = np.asarray([0, 1], dtype=np.uint8)
    actor_mesh = vedo.Mesh(mesh)

    assert apply_texture_brick_cell_colors(actor_mesh, mesh, "#3B5323", "#C2410C")
    assert actor_mesh.mapper.GetScalarVisibility() == 1


def test_advanced_pattern_owns_one_central_color_control() -> None:
    from types import SimpleNamespace
    from unittest.mock import patch
    from ui_components.texture_studio_mixin import TextureStudioPageMixin
    from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin
    from ui_components.render_camera_scene_mixin import RenderCameraSceneMixin
    calls = []
    app = SimpleNamespace(inputs={}, advanced_brick_color="#123456", choose_advanced_brick_color=lambda: calls.append("color"))
    builder = SimpleNamespace(app=app)
    button = TextureStudioPageMixin._advanced_brick_color_button(builder)
    button.click()
    assert calls == ["color"]
    assert "#123456" in button.styleSheet()
    TextureStudioPageMixin._register_pattern_inputs(builder, "angle", "minus", "plus", {"color_btn": button})
    assert app.inputs["Pattern_color_btn"] is button
    pattern = object()
    host = SimpleNamespace(_advanced_brick_definition=lambda: pattern, _brick_preview_color=lambda: "#123456")
    with patch("services.texture.advanced_brick_visual_texture.build_advanced_brick_visual_texture", return_value="image") as build:
        assert MainWindowGeometryProjectMixin._advanced_brick_preview_texture(host) == "image"
    build.assert_called_once_with(pattern, "#123456", None)
    host = SimpleNamespace(_advanced_brick_color=lambda: "#123456")
    with patch("ui_components.texture_brick_cell_colors.apply_texture_brick_cell_colors", return_value=True) as color:
        assert RenderCameraSceneMixin._apply_texture_brick_colors(host, "actor", "mesh", "#ffffff")
    color.assert_called_once_with("actor", "mesh", "#ffffff", "#123456")


def test_export_path_still_uses_geometry_arrays_only() -> None:
    from types import SimpleNamespace
    from ui_components.geometry_background_callbacks_mixin import GeometryBackgroundCallbacksMixin
    points = np.asarray([[0, 0, 0], [1, 0, 0], [0, 1, 0]])
    mesh = SimpleNamespace(points=points, faces=np.asarray([3, 0, 1, 2]))
    vertices, faces = GeometryBackgroundCallbacksMixin._export_mesh_arrays(None, mesh)
    np.testing.assert_array_equal(vertices, points)
    np.testing.assert_array_equal(faces, [[0, 1, 2]])
