import ast
import unittest
import pytest
from source_behavior_fixtures import clean_widgets as clean_widgets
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


@pytest.mark.usefixtures("clean_widgets")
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
        tree = ast.parse((ROOT / "ui_components" / "render_scalar_settings_mixin.py").read_text(encoding="utf-8"))
        self.assertTrue(any(isinstance(node, ast.ImportFrom) and node.module == "ui_components.render_style_constants" for node in ast.walk(tree)))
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
        from PyQt6.QtWidgets import QMenu, QPushButton
        from ui_components.render_scalar_settings_mixin import RenderScalarSettingsMixin
        owner = RenderScalarSettingsMixin()
        colors = []
        owner._set_surface_mesh_edge_color = colors.append
        menu = QMenu()
        widget = owner._surface_mesh_edge_color_widget(menu)
        widget.setParent(menu)
        buttons = widget.findChildren(QPushButton)
        self.assertEqual(len(SURFACE_MESH_EDGE_COLOR_SWATCHES), len(buttons))
        self.assertGreaterEqual(len(buttons), 8)
        for button, color in zip(buttons, SURFACE_MESH_EDGE_COLOR_SWATCHES):
            button.ensurePolished()
            self.assertEqual(color.lower(), button.palette().button().color().name())
            button.click()
        self.assertEqual(list(SURFACE_MESH_EDGE_COLOR_SWATCHES), colors)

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
        import vtk
        from types import SimpleNamespace
        from unittest.mock import Mock
        from ui_components.render_mixin import RenderMixin
        owner = RenderMixin()
        owner.plotter = SimpleNamespace(renderer=Mock())
        lut = vtk.vtkLookupTable()
        lut.Build()
        bar = owner._add_vtk_scalarbar(lut, 0, 1)
        self.assertEqual("Density", bar.GetTitle())
        self.assertEqual("%.2f", bar.GetLabelFormat())
        owner.plotter.renderer.AddActor2D.assert_called_once_with(bar)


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


def test_preview_installs_scalar_interaction_filter(clean_widgets, monkeypatch):
    from unittest.mock import Mock
    from PyQt6.QtCore import QEvent, QPointF, Qt
    from PyQt6.QtGui import QMouseEvent
    from PyQt6.QtWidgets import QApplication, QWidget
    from ui_components.main_window_layout import MainWindowLayoutMixin
    from ui_components.scalar_bar_interaction_filter import ScalarBarInteractionFilter
    class Host(MainWindowLayoutMixin, QWidget):
        pass
    host = Host()
    host.preview_loading_label = Mock()
    host.preview_container = host
    host._clear_failed_preview_viewport = Mock()
    host._write_preview_viewport_error = Mock()
    monkeypatch.setattr("ui_components.cursor_zoom_vtk_interactor.CursorZoomVTKInteractor", lambda parent, controller: QWidget(parent))
    # Stop before allocating VTK's native renderer, after the actual filter installation.
    monkeypatch.setattr("vedo.Plotter", Mock(side_effect=RuntimeError("native renderer excluded")))
    host._initialize_preview_viewport()
    event_filter = host._scalar_bar_interaction_filter
    assert isinstance(event_filter, ScalarBarInteractionFilter)
    presses = []
    monkeypatch.setattr(event_filter, "_handle_press", lambda widget, event: presses.append(widget) or True)
    event = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(1, 1), QPointF(1, 1), Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(host.preview_vtk_widget, event)
    assert presses == [host.preview_vtk_widget]
    host.preview_vtk_widget.removeEventFilter(event_filter)
