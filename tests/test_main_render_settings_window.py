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


import pytest
from source_behavior_fixtures import behavior_window  # noqa: F401


class MainRenderSettingsWindowTest(unittest.TestCase):
    """Protect the single-viewport Render settings path."""

    @pytest.fixture(autouse=True)
    def _behavior_host(self, window):
        self.window = window

    def settings(self):
        w = self.window
        if getattr(w, "main_render_settings_window", None) is None:
            w.main_render_settings_window = MainRenderSettingsWindow(
                w, w.render_preset_repository
            )
        return w.main_render_settings_window

    def test_settings_window_uses_the_main_plotter(self):
        settings = self.settings()
        self.assertIs(self.window.plotter, settings._plotter)
        self.assertIs(self.window, settings.parentWidget())
        self.assertFalse(any("QVTK" in type(c).__name__ for c in settings.children()))

    def test_settings_window_has_fixed_dimensions(self):
        from PySide6.QtCore import QSize, Qt

        settings = self.settings()
        expected = QSize(300, 760)
        self.assertEqual(settings.minimumSize(), expected)
        self.assertEqual(settings.maximumSize(), expected)
        settings.resize(500, 500)
        self.assertEqual(settings.size(), expected)
        self.assertFalse(settings.windowFlags() & Qt.WindowType.WindowMaximizeButtonHint)

    def test_render_button_cannot_restore_the_old_preview(self):
        from unittest.mock import Mock

        host = RenderExportMixin()
        host.current_model = object()
        host._show_main_render_settings = Mock()
        host.show_render_settings()
        host._show_main_render_settings.assert_called_once_with()

    def test_render_exposes_material_color_without_duplicate_view_controls(self):
        from unittest.mock import patch
        from PySide6.QtGui import QColor
        from PySide6.QtWidgets import QGroupBox

        settings = self.settings()
        self.assertTrue(
            {"View", "Color"}.isdisjoint(
                {g.title() for g in settings.findChildren(QGroupBox)}
            )
        )
        with (
            patch(
                "ui_components.main_render_settings_window.QColorDialog.getColor",
                return_value=QColor("#123456"),
            ),
            patch.object(settings, "_on_material") as update,
            patch.object(self.window, "_sync_material_color_controls") as sync,
        ):
            settings._render_color_button.click()
        self.assertEqual("#123456", self.window.current_color)
        sync.assert_called_once_with()
        update.assert_called_once_with()

    def test_material_refresh_cannot_restore_the_opening_color(self):
        settings = self.settings()
        settings._color = "#ABCDEF"
        self.window.current_color = "#123456"
        self.window.current_tone = 0
        settings._apply_material()
        self.assertEqual("#123456", settings._color)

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

    def test_settings_window_is_right_aligned_on_every_show(self):
        from unittest.mock import patch

        settings = self.settings()
        with patch(
            "ui_components.main_render_settings_window.move_window_to_screen_right"
        ) as move:
            for _ in range(2):
                settings.show()
                settings.hide()
        self.assertEqual(2, move.call_count)
        move.assert_called_with(settings, self.window)

    def test_right_edge_placement_uses_screen_geometry(self) -> None:
        """Placement must use the anchor screen instead of a fixed offset."""
        from ui_components.window_screen_placement import move_window_to_screen_right

        screen_geometry = _FakeRect(100, 40, 1200, 800)
        anchor = _FakeAnchor(screen_geometry, _FakeRect(240, 120, 900, 700))
        window = _FakeWindow(_FakeRect(0, 0, 300, 500))

        move_window_to_screen_right(window, anchor)

        self.assertEqual((1000, 120), window.position)

    def test_render_preview_is_active_only_while_window_is_open(self):
        from unittest.mock import Mock, patch

        settings = self.settings()
        state = Mock()
        with (
            patch(
                "ui_components.main_render_settings_window.MainRenderPreviewState.capture",
                return_value=state,
            ),
            patch.object(settings, "_full_refresh") as refresh,
        ):
            settings._preview_state = None
            settings._start_preview_session()
            settings._start_preview_session()
            self.assertIs(state, settings._preview_state)
            refresh.assert_called_once_with()
            settings._restore_preview_session()
            state.restore.assert_called_once_with(self.window)
            self.assertIsNone(settings._preview_state)
            settings.refresh_target()
            self.assertEqual(1, refresh.call_count)

    def test_settings_window_is_owned_and_closed_with_the_application(self):
        from PySide6.QtCore import QCoreApplication, QEvent
        from shiboken6 import isValid

        settings = self.settings()
        self.assertIs(self.window, settings.parentWidget())
        self.window._close_main_render_settings()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertFalse(isValid(settings))
        self.assertIsNone(self.window.main_render_settings_window)

    def test_axes_toggle_controls_only_the_large_scene_axes(self):
        from unittest.mock import Mock
        from types import SimpleNamespace

        settings = self.settings()
        old = object()
        self.window.current_axes_actor = old
        self.window.orientation_widget = Mock()
        settings._plotter = SimpleNamespace(remove=Mock())
        settings._remove_axes_actor()
        settings._plotter.remove.assert_called_once_with(old)
        self.window.orientation_widget.SetEnabled.assert_not_called()
        self.assertIsNone(self.window.current_axes_actor)
        settings._plotter = self.window.plotter

    def test_axes_toggle_never_updates_the_corner_orientation_widget(self) -> None:
        """Both Axes states must operate without touching the mini axes."""
        probe = _AxesToggleProbe()

        probe._toggle_axes(True)
        probe._toggle_axes(False)

        self.assertEqual(["replace", "remove"], probe.axis_actions)
        self.assertEqual(2, probe._plotter.render_count)

    def test_duplicate_display_controls_are_absent_from_render(self):
        settings = self.settings()
        for name in (
            "_cb_edges",
            "_cb_gradient",
            "_cb_field",
            "_toggle_edges",
            "_toggle_gradient",
            "_toggle_field",
        ):
            self.assertFalse(hasattr(settings, name), name)

    def test_display_remains_the_canonical_control_source(self):
        from PySide6.QtWidgets import QPushButton

        w = self.window
        for button in (w.gradient_button, w.field_view_button):
            self.assertIsInstance(button, QPushButton)
            self.assertTrue(button.isCheckable())
        self.assertIsInstance(w._make_display_mesh_edges_button(), QPushButton)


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
