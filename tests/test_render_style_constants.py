import ast
import unittest
from pathlib import Path

from ui_components.render_style_constants import (
    REGION_RENDER_COLORS,
    SCALAR_BAR_FONT_OPTIONS,
    SCALAR_BAR_TEXT_COLORS,
    SURFACE_MESH_EDGE_COLOR,
    SURFACE_MESH_EDGE_LINE_WIDTH,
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
    "SCALAR_BAR_FONT_OPTIONS",
    "SCALAR_BAR_TEXT_COLORS",
    "SURFACE_MESH_EDGE_COLOR",
    "SURFACE_MESH_EDGE_LINE_WIDTH",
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
        source = (ROOT / "ui_components" / "render_scalar_mixin.py").read_text(encoding="utf-8")
        self.assertIn("from ui_components.render_style_constants import", source)
        self.assertGreaterEqual(len(REGION_RENDER_COLORS), 8)
        self.assertGreaterEqual(len(SCALAR_BAR_FONT_OPTIONS), 5)
        self.assertGreaterEqual(len(SCALAR_BAR_TEXT_COLORS), 5)

    def test_main_mesh_actor_shows_surface_mesh_edges(self) -> None:
        """Generated surface actors must show the triangle network when enabled."""
        from ui_components.render_mixin import RenderMixin

        prop = _FakeActorProperty()
        actor = _FakeActor(prop)
        dummy = type(
            "DummyRender",
            (RenderMixin,),
            {"designer_render_enabled": False, "surface_mesh_edges_enabled": True},
        )()

        dummy._style_main_mesh_actor(actor)

        self.assertTrue(prop.edge_visible)
        self.assertEqual(SURFACE_MESH_EDGE_COLOR, "#1F2937")
        self.assertEqual(SURFACE_MESH_EDGE_LINE_WIDTH, prop.line_width)
        self.assertIsNotNone(prop.edge_color)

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
        self.line_width = None

    def EdgeVisibilityOn(self) -> None:
        self.edge_visible = True

    def EdgeVisibilityOff(self) -> None:
        self.edge_visible = False

    def SetEdgeColor(self, *color) -> None:
        self.edge_color = color

    def SetLineWidth(self, line_width: float) -> None:
        self.line_width = line_width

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
