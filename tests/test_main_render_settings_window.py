"""Regression coverage for the main viewport Render settings window."""

from pathlib import Path
import unittest

from ui_components.main_render_settings_window import MainRenderSettingsWindow
from ui_components.main_window_state_constants import (
    DEFAULT_LIGHT_AZIMUTH_DEGREES,
    DEFAULT_LIGHT_ELEVATION_DEGREES,
    DEFAULT_MATERIAL_METALLIC,
    DEFAULT_MATERIAL_ROUGHNESS,
)
from ui_components.custom_widgets import _azimuth_to_slider, _elevation_to_slider
from ui_components.render_export_mixin import RenderExportMixin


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

    def test_render_exposes_material_color_without_duplicate_view_controls(self) -> None:
        """Render exposes a compact material picker and shares the owner color."""
        source = SETTINGS_PATH.read_text(encoding="utf-8")

        self.assertNotIn('QGroupBox("View")', source)
        self.assertNotIn('QGroupBox("Color")', source)
        self.assertIn("QColorDialog.getColor", source)
        self.assertIn("self._owner.current_color = selected.name()", source)
        self.assertNotIn("set_color_picker_purpose", source)

    def test_material_refresh_cannot_restore_the_opening_color(self) -> None:
        """Lighting and material refreshes must read the latest owner color."""
        probe = _RenderColorSyncProbe("#123456", "#ABCDEF")

        MainRenderSettingsWindow._sync_material_color_from_owner(probe)

        self.assertEqual("#123456", probe._color)
        source = SETTINGS_PATH.read_text(encoding="utf-8")
        material_block = source.split("def _apply_material(self)", 1)[1]
        material_block = material_block.split("def _sync_material_color_from_owner", 1)[0]
        self.assertIn("self._sync_material_color_from_owner()", material_block)

    def test_render_opens_before_lazy_appearance_controls_exist(self) -> None:
        """Render defaults must not require the Appearance section widgets."""
        owner = _LazyAppearanceOwner()
        probe = _RenderSettingsControlProbe(owner)

        values = probe._initial_control_values()

        self.assertEqual(_default_render_control_values(), values)

    def test_render_uses_current_appearance_controls_when_available(self) -> None:
        """Render must read the current values after Appearance is constructed."""
        owner = _LazyAppearanceOwner()
        owner.roughness_slider = _ValueWidget(41)
        owner.metallic_slider = _ValueWidget(52)
        owner.light_az_slider = _ValueWidget(63)
        owner.light_el_slider = _ValueWidget(74)

        values = _RenderSettingsControlProbe(owner)._initial_control_values()

        self.assertEqual((41, 52, 63, 74), values)

    def test_render_close_restores_the_toolbar_button_state(self) -> None:
        """Closing Render must restore its toolbar button to the normal color."""
        owner = _RenderButtonOwner()
        probe = _RenderCloseProbe(owner)
        event = _CloseEvent()

        MainRenderSettingsWindow.closeEvent(probe, event)

        self.assertEqual([False], owner.active_states)
        self.assertTrue(probe.hidden)
        self.assertTrue(event.accepted)

    def test_models_first_guard_restores_the_toolbar_button_state(self) -> None:
        """A Render click without a model must not leave its button active."""
        probe = _NoModelRenderProbe()

        probe.show_render_settings()

        self.assertFalse(probe.render_button.checked)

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

    def test_axes_toggle_controls_only_the_large_scene_axes(self) -> None:
        """The Render Axes toggle must leave the corner orientation widget alone."""
        source = SETTINGS_PATH.read_text(encoding="utf-8")

        self.assertIn('getattr(self._owner, "current_axes_actor", None)', source)
        self.assertNotIn('getattr(self._owner, "orientation_widget", None)', source)
        self.assertNotIn("widget.SetEnabled", source)

    def test_axes_toggle_never_updates_the_corner_orientation_widget(self) -> None:
        """Both Axes states must operate without touching the mini axes."""
        probe = _AxesToggleProbe()

        probe._toggle_axes(True)
        probe._toggle_axes(False)

        self.assertEqual(["replace", "remove"], probe.axis_actions)
        self.assertEqual(2, probe._plotter.render_count)

    def test_duplicate_display_controls_are_absent_from_render(self) -> None:
        """Removed Render controls and their fallback handlers must stay absent."""
        paths = (
            SETTINGS_PATH,
            ROOT / "ui_components" / "compare_render_controls_mixin.py",
            ROOT / "ui_components" / "compare_camera_export_mixin.py",
        )
        render_source = "\n".join(path.read_text(encoding="utf-8") for path in paths)
        for identifier in ("_cb_edges", "_cb_gradient", "_cb_field", "_toggle_edges", "_toggle_gradient", "_toggle_field"):
            self.assertNotIn(identifier, render_source)

    def test_display_remains_the_canonical_control_source(self) -> None:
        """Gradient, Field, and Edges must remain available under Display."""
        source = (ROOT / "ui_components" / "main_window_layout.py").read_text(encoding="utf-8")

        self.assertIn("self.gradient_button", source)
        self.assertIn("self.field_view_button", source)
        self.assertIn("def _make_display_mesh_edges_button", source)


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


class _RenderColorSyncProbe:
    def __init__(self, current_color: str, stale_color: str) -> None:
        self._owner = _RenderColorOwner(current_color)
        self._color = stale_color


class _RenderColorOwner:
    def __init__(self, current_color: str) -> None:
        self._current_color = current_color

    def _current_material_render_color(self) -> str:
        return self._current_color


class _LazyAppearanceOwner(RenderExportMixin):
    pass


class _RenderSettingsControlProbe:
    _initial_control_values = MainRenderSettingsWindow._initial_control_values

    def __init__(self, owner: _LazyAppearanceOwner) -> None:
        self._owner = owner


class _ValueWidget:
    def __init__(self, value: int) -> None:
        self._value = value

    def value(self) -> int:
        return self._value


class _RenderButtonOwner:
    def __init__(self) -> None:
        self.active_states: list[bool] = []

    def _set_render_settings_button_active(self, active: bool) -> None:
        self.active_states.append(active)


class _RenderCloseProbe:
    def __init__(self, owner: _RenderButtonOwner) -> None:
        self._owner = owner
        self.hidden = False

    def _restore_preview_session(self) -> None:
        pass

    def hide(self) -> None:
        self.hidden = True


class _CloseEvent:
    def __init__(self) -> None:
        self.accepted = False

    def accept(self) -> None:
        self.accepted = True


class _NoModelRenderProbe(RenderExportMixin):
    def __init__(self) -> None:
        self.current_model = None
        self.render_button = _CheckableButton()
        self.status = _StatusLabel()

    @staticmethod
    def tr(text: str) -> str:
        return text


class _CheckableButton:
    def __init__(self) -> None:
        self.checked = True

    def blockSignals(self, _blocked: bool) -> None:
        pass

    def setChecked(self, checked: bool) -> None:
        self.checked = checked


class _StatusLabel:
    def setText(self, _text: str) -> None:
        pass


class _AxesToggleProbe:
    _toggle_axes = MainRenderSettingsWindow._toggle_axes

    def __init__(self) -> None:
        self._owner = _AxesToggleOwner()
        self._plotter = _RenderCounter()
        self.axis_actions: list[str] = []

    def _replace_axes_actor(self) -> None:
        self.axis_actions.append("replace")

    def _remove_axes_actor(self) -> None:
        self.axis_actions.append("remove")


class _AxesToggleOwner:
    orientation_widget = object()


class _RenderCounter:
    def __init__(self) -> None:
        self.render_count = 0

    def render(self) -> None:
        self.render_count += 1


def _default_render_control_values() -> tuple[int, int, int, int]:
    return (
        DEFAULT_MATERIAL_ROUGHNESS,
        DEFAULT_MATERIAL_METALLIC,
        _azimuth_to_slider(DEFAULT_LIGHT_AZIMUTH_DEGREES),
        _elevation_to_slider(DEFAULT_LIGHT_ELEVATION_DEGREES),
    )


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
