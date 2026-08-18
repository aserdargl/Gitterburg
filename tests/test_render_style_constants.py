import ast
import unittest
from pathlib import Path

from ui_components.render_style_constants import (
    REGION_RENDER_COLORS,
    SCALAR_BAR_DEFAULT_TITLE,
    SCALAR_BAR_DEFAULT_PRECISION,
    SCALAR_BAR_LABEL_FORMAT,
    SCALAR_BAR_FONT_OPTIONS,
    SCALAR_BAR_FONT_SIZE_MAX,
    SCALAR_BAR_FONT_SIZE_MIN,
    SCALAR_BAR_FONT_SIZE_OPTIONS,
    SCALAR_BAR_TEXT_COLORS,
    SURFACE_MESH_EDGE_COLOR,
    SURFACE_MESH_EDGE_COLOR_SWATCHES,
    SURFACE_MESH_EDGE_LINE_WIDTH,
    SURFACE_MESH_EDGE_OPACITY,
    VEDO_SCALAR_BAR_LABEL_FORMAT,
)


ROOT = Path(__file__).resolve().parents[1]
RENDER_MODULES = (
    "render_mixin.py",
    "render_camera_scene_mixin.py",
    "render_export_mixin.py",
    "render_scalar_mixin.py",
    "render_section_mixin.py",
)
CENTRAL_CONSTANTS = {
    "REGION_RENDER_COLORS",
    "SCALAR_BAR_DEFAULT_TITLE",
    "SCALAR_BAR_FONT_OPTIONS",
    "SCALAR_BAR_FONT_SIZE_MAX",
    "SCALAR_BAR_FONT_SIZE_MIN",
    "SCALAR_BAR_FONT_SIZE_OPTIONS",
    "SCALAR_BAR_LABEL_FORMAT",
    "SCALAR_BAR_TEXT_COLORS",
    "SURFACE_MESH_EDGE_COLOR",
    "SURFACE_MESH_EDGE_COLOR_SWATCHES",
    "SURFACE_MESH_EDGE_LINE_WIDTH",
    "SURFACE_MESH_EDGE_OPACITY",
    "VEDO_SCALAR_BAR_LABEL_FORMAT",
}


class RenderStyleConstantsTest(unittest.TestCase):
    """Regression checks for shared render style constants."""

    def test_render_style_constants_are_centralized(self) -> None:
        """Render modules must not redefine shared palettes locally."""
        for module_name in RENDER_MODULES:
            path = ROOT / "ui_components" / module_name
            assigned_names = _assigned_names(path)
            self.assertFalse(
                CENTRAL_CONSTANTS & assigned_names,
                f"{module_name} redefines shared render constants.",
            )

    def test_scalar_mixin_uses_central_render_style_constants(self) -> None:
        """Scalar rendering must read palette and font options from one source."""
        source = (ROOT / "ui_components" / "render_scalar_settings_mixin.py").read_text(encoding="utf-8")
        self.assertIn("from ui_components.render_style_constants import", source)
        self.assertGreaterEqual(len(REGION_RENDER_COLORS), 8)
        self.assertGreaterEqual(len(SCALAR_BAR_FONT_OPTIONS), 5)
        self.assertGreaterEqual(len(SCALAR_BAR_TEXT_COLORS), 5)
        self.assertEqual(SCALAR_BAR_FONT_SIZE_MIN, min(SCALAR_BAR_FONT_SIZE_OPTIONS))
        self.assertEqual(SCALAR_BAR_FONT_SIZE_MAX, max(SCALAR_BAR_FONT_SIZE_OPTIONS))

    def test_main_mesh_actor_shows_surface_mesh_edges(self) -> None:
        """Generated surface actors must show the triangle network when enabled."""
        from ui_components.render_mixin import RenderMixin

        prop = _FakeActorProperty()
        actor = _FakeActor(prop)
        dummy = type(
            "DummyRender",
            (RenderMixin,),
            {
                "current_color": "#FFFFFF",
                "current_tone": 0,
                "designer_render_enabled": False,
                "surface_mesh_edges_enabled": True,
                "surface_mesh_edge_color": SURFACE_MESH_EDGE_COLOR,
                "surface_mesh_edge_opacity": SURFACE_MESH_EDGE_OPACITY,
            },
        )()

        dummy._style_main_mesh_actor(actor)

        self.assertTrue(prop.edge_visible)
        self.assertEqual(SURFACE_MESH_EDGE_COLOR, "#1F2937")
        self.assertEqual(SURFACE_MESH_EDGE_LINE_WIDTH, prop.line_width)
        self.assertEqual(1.0, prop.edge_opacity)
        self.assertIsNotNone(prop.edge_color)

    def test_surface_mesh_edge_color_and_opacity_use_display_settings(self) -> None:
        """Mesh-line opacity must not dim the material or edge color."""
        from ui_components.render_mixin import RenderMixin

        prop = _FakeActorProperty()
        actor = _FakeActor(prop)
        dummy = type(
            "DummyRender",
            (RenderMixin,),
            {
                "current_color": "#FFFFFF",
                "current_tone": 0,
                "designer_render_enabled": False,
                "surface_mesh_edges_enabled": True,
                "surface_mesh_edge_color": "#000000",
                "surface_mesh_edge_opacity": 50,
            },
        )()

        dummy._style_main_mesh_actor(actor)

        self.assertTrue(prop.edge_visible)
        self.assertEqual((0.0, 0.0, 0.0), prop.edge_color)
        self.assertEqual(0.5, prop.edge_opacity)

    def test_surface_mesh_edge_color_uses_mini_picker_swatches(self) -> None:
        """Display menu must use the compact mesh-line color picker."""
        source = (ROOT / "ui_components" / "render_scalar_settings_mixin.py").read_text(encoding="utf-8")
        self.assertIn("_surface_mesh_edge_color_widget", source)
        self.assertIn("SURFACE_MESH_EDGE_COLOR_SWATCHES", source)
        self.assertGreaterEqual(len(SURFACE_MESH_EDGE_COLOR_SWATCHES), 8)
        self.assertNotIn("QColorDialog.getColor", source)

    def test_surface_mesh_edge_opacity_clamps_slider_values(self) -> None:
        """Mesh-line opacity must accept slider values and clamp project fallbacks."""
        from ui_components.render_mixin import RenderMixin

        dummy = type("DummyRender", (RenderMixin,), {})()
        dummy._style_current_surface_mesh_actors = lambda: None
        dummy._set_surface_mesh_edge_opacity(135)

        self.assertEqual(100, dummy.surface_mesh_edge_opacity)

    def test_main_mesh_actor_hides_surface_mesh_edges_when_disabled(self) -> None:
        """Generated surface actors must not restore forced mesh lines when disabled."""
        from ui_components.render_mixin import RenderMixin

        prop = _FakeActorProperty()
        actor = _FakeActor(prop)
        dummy = type(
            "DummyRender",
            (RenderMixin,),
            {"designer_render_enabled": False, "surface_mesh_edges_enabled": False},
        )()

        dummy._style_main_mesh_actor(actor)

        self.assertFalse(prop.edge_visible)

    def test_scalar_bar_labels_use_one_percent_precision(self) -> None:
        """Gradient scalar bars must not restore per-mille label precision."""
        from ui_components.render_mixin import RenderMixin

        self.assertEqual("%.2f", SCALAR_BAR_LABEL_FORMAT)
        owner = RenderMixin()
        self.assertEqual("%.2f", owner._scalar_bar_label_format(0.0, 0.0005))
        owner.scalar_bar_precision = 4
        self.assertEqual("%.4f", owner._scalar_bar_label_format(0.0, 0.0005))
        self.assertEqual(2, SCALAR_BAR_DEFAULT_PRECISION)
        self.assertEqual("Density", SCALAR_BAR_DEFAULT_TITLE)
        self.assertEqual(":.2f", VEDO_SCALAR_BAR_LABEL_FORMAT)

    def test_scalar_bar_paths_do_not_use_legacy_local_formats_or_titles(self) -> None:
        """Scalar bar paths must not bypass the shared two-decimal Density format."""
        camera_source = (ROOT / "ui_components" / "render_camera_scene_mixin.py").read_text(encoding="utf-8")
        compare_source = (ROOT / "ui_components" / "compare_render_controls_mixin.py").read_text(encoding="utf-8")
        layout_source = (ROOT / "ui_components" / "main_window_layout.py").read_text(encoding="utf-8")

        for legacy_format in ('"%.3f"', '"%.4f"', '"%.5f"', '":6.4g"', "_visualization_label or"):
            self.assertNotIn(legacy_format, camera_source)
            self.assertNotIn(legacy_format, compare_source)
        self.assertIn("ScalarBarInteractionFilter(self)", layout_source)
        self.assertIn("preview_vtk_widget.installEventFilter", layout_source)


def _assigned_names(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Assign):
            names.update(target.id for target in node.targets if isinstance(target, ast.Name))
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return names


class _FakeActor:
    def __init__(self, prop: "_FakeActorProperty") -> None:
        self._prop = prop

    def GetProperty(self) -> "_FakeActorProperty":
        return self._prop


class _FakeActorProperty:
    def __init__(self) -> None:
        self.edge_visible = False
        self.edge_color = None
        self.edge_opacity = None
        self.line_width = None
        self.opacity = None

    def EdgeVisibilityOn(self) -> None:
        self.edge_visible = True

    def EdgeVisibilityOff(self) -> None:
        self.edge_visible = False

    def SetEdgeColor(self, *color) -> None:
        self.edge_color = color

    def SetLineWidth(self, line_width: float) -> None:
        self.line_width = line_width

    def SetEdgeOpacity(self, opacity: float) -> None:
        self.edge_opacity = opacity

    def SetOpacity(self, opacity: float) -> None:
        self.opacity = opacity

    def SetInterpolationToFlat(self) -> None:
        pass

    def SetAmbient(self, _value: float) -> None:
        pass

    def SetDiffuse(self, _value: float) -> None:
        pass

    def SetSpecular(self, _value: float) -> None:
        pass

    def SetSpecularPower(self, _value: float) -> None:
        pass


if __name__ == "__main__":
    unittest.main()
