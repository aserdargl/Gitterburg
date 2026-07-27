"""Regression coverage for the main viewport Render settings window."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SETTINGS_PATH = ROOT / "ui_components" / "main_render_settings_window.py"
EXPORT_MIXIN_PATH = ROOT / "ui_components" / "render_export_mixin.py"
PLACEMENT_PATH = ROOT / "ui_components" / "window_screen_placement.py"


class MainRenderSettingsWindowTest(unittest.TestCase):
    """Protect the single-viewport Render settings path."""

    def test_settings_window_uses_the_main_plotter(self) -> None:
        """Render settings must target the existing viewport renderer."""
        source = SETTINGS_PATH.read_text(encoding="utf-8")

        self.assertIn("class MainRenderSettingsWindow", source)
        self.assertIn("self._plotter = self._owner.plotter", source)
        self.assertNotIn("class _VedoCompareWindow", source)
        self.assertNotIn("QVTKRenderWindowInteractor", source)
        self.assertNotIn("vedo_module().Plotter", source)

    def test_render_button_cannot_restore_the_old_preview(self) -> None:
        """The Render action must open settings without copying model geometry."""
        source = EXPORT_MIXIN_PATH.read_text(encoding="utf-8")

        show_block = source.split("def show_render_settings", maxsplit=1)[1]
        show_block = show_block.split("def _show_main_render_settings", maxsplit=1)[0]
        self.assertIn("self._show_main_render_settings()", show_block)
        self.assertNotIn("_VedoCompareWindow", source)
        self.assertNotIn("_open_single_renderer", source)
        self.assertNotIn("compare_renderers", source)

    def test_redundant_view_and_color_controls_cannot_return(self) -> None:
        """Render settings must defer camera and mesh color to the main screen."""
        source = SETTINGS_PATH.read_text(encoding="utf-8")

        self.assertNotIn('QGroupBox("View")', source)
        self.assertNotIn('QGroupBox("Color")', source)
        self.assertNotIn("QColorDialog", source)
        self.assertNotIn("set_color_picker_purpose", source)

    def test_settings_window_is_right_aligned_on_every_show(self) -> None:
        """Showing an existing settings window must restore right-edge placement."""
        settings_source = SETTINGS_PATH.read_text(encoding="utf-8")
        placement_source = PLACEMENT_PATH.read_text(encoding="utf-8")
        export_source = EXPORT_MIXIN_PATH.read_text(encoding="utf-8")

        self.assertIn("def showEvent(self, event)", settings_source)
        self.assertIn("move_window_to_screen_right(self, self._owner)", settings_source)
        self.assertIn("available.x() + available.width() - frame.width()", placement_source)
        self.assertNotIn("window.move(self.x() + 80, self.y() + 80)", export_source)

    def test_right_edge_placement_uses_screen_geometry(self) -> None:
        """Placement must use the anchor screen instead of a fixed offset."""
        from ui_components.window_screen_placement import move_window_to_screen_right

        screen_geometry = _FakeRect(100, 40, 1200, 800)
        anchor = _FakeAnchor(screen_geometry, _FakeRect(240, 120, 900, 700))
        window = _FakeWindow(_FakeRect(0, 0, 300, 500))

        move_window_to_screen_right(window, anchor)

        self.assertEqual((1000, 120), window.position)

    def test_render_preview_is_active_only_while_window_is_open(self) -> None:
        """Hidden settings must not reapply Render styling after restoration."""
        source = SETTINGS_PATH.read_text(encoding="utf-8")

        self.assertIn("self._preview_state = MainRenderPreviewState.capture", source)
        self.assertIn("self._preview_state.restore(self._owner)", source)
        self.assertIn("if self._preview_state is not None:", source)
        self.assertNotIn("self._build_settings_window()\n        self._full_refresh()", source)

    def test_settings_window_is_owned_and_closed_with_the_application(self) -> None:
        """The Render window must not outlive its main application window."""
        settings_source = SETTINGS_PATH.read_text(encoding="utf-8")
        main_source = (ROOT / "ui_components" / "main_window_geometry_project_mixin.py").read_text(encoding="utf-8")

        self.assertIn("super().__init__(owner, Qt.WindowType.Window)", settings_source)
        close_block = main_source.split("def closeEvent(self, event)", 1)[1]
        self.assertIn("self._close_main_render_settings()", close_block)
        self.assertIn("window.deleteLater()", EXPORT_MIXIN_PATH.read_text(encoding="utf-8"))

    def test_axes_toggle_controls_every_main_viewport_axis_source(self) -> None:
        """Old main-scene and corner axes must not bypass the Render toggle."""
        source = SETTINGS_PATH.read_text(encoding="utf-8")

        self.assertIn('getattr(self._owner, "current_axes_actor", None)', source)
        self.assertIn('getattr(self._owner, "orientation_widget", None)', source)
        self.assertIn("widget.SetEnabled(int(visible))", source)


class _FakeRect:
    def __init__(self, x: int, y: int, width: int, height: int) -> None:
        self._values = (x, y, width, height)

    def x(self) -> int:
        return self._values[0]

    def y(self) -> int:
        return self._values[1]

    def width(self) -> int:
        return self._values[2]

    def height(self) -> int:
        return self._values[3]

    def top(self) -> int:
        return self.y()


class _FakeScreen:
    def __init__(self, geometry: _FakeRect) -> None:
        self._geometry = geometry

    def availableGeometry(self) -> _FakeRect:
        return self._geometry


class _FakeHandle:
    def __init__(self, screen: _FakeScreen) -> None:
        self._screen = screen

    def screen(self) -> _FakeScreen:
        return self._screen


class _FakeAnchor:
    def __init__(self, screen_geometry: _FakeRect, frame: _FakeRect) -> None:
        self._handle = _FakeHandle(_FakeScreen(screen_geometry))
        self._frame = frame

    def windowHandle(self) -> _FakeHandle:
        return self._handle

    def frameGeometry(self) -> _FakeRect:
        return self._frame


class _FakeWindow:
    def __init__(self, frame: _FakeRect) -> None:
        self._frame = frame
        self.position = None

    def frameGeometry(self) -> _FakeRect:
        return self._frame

    def move(self, x_position: int, y_position: int) -> None:
        self.position = (x_position, y_position)


if __name__ == "__main__":
    unittest.main()
