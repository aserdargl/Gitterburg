from __future__ import annotations

import unittest
from unittest.mock import patch

from services.render_result import RenderResult
from services.mesh_workspace import MESH_WORKSPACE_SOLID_READY, SolidMeshResult
from ui_components.main_window_generation_mixin import MainWindowGenerationMixin


class SolidPhaseButtonStateTest(unittest.TestCase):
    """Regression tests for Solid button active state."""

    def test_success_creates_solid_mesh_and_keeps_button_active(self) -> None:
        """Solid must create a tetrahedral solid mesh, not just relabel the surface."""
        window = _window(RenderResult.available())

        with patch("ui_components.main_window_generation_mixin.prepare_solid_mesh") as prepare:
            prepare.return_value = SolidMeshResult(True, MESH_WORKSPACE_SOLID_READY, "tet-mesh")
            window.apply_solid_phase_to_current_model()

        prepare.assert_called_once_with("surface-mesh", "surface-model")
        self.assertEqual("surface-model", window.current_model)
        self.assertEqual("tet-mesh", window.current_solid_mesh)
        self.assertTrue(window.sticky_solid_phase_btn.checked)
        self.assertFalse(window.sticky_solid_phase_btn.font_value.strikeout)

    def test_failed_prepare_returns_button_to_inactive_state(self) -> None:
        """Failed Solid preparation must not leave a false active button."""
        window = _window(RenderResult.available())

        with patch("ui_components.main_window_generation_mixin.prepare_solid_mesh") as prepare:
            prepare.return_value = SolidMeshResult(False, "Solid failed")
            window._on_solid_phase_button_toggled(True)

        self.assertFalse(window.sticky_solid_phase_btn.checked)
        self.assertTrue(window.sticky_solid_phase_btn.font_value.strikeout)

    def test_missing_surface_mesh_build_failure_keeps_button_inactive(self) -> None:
        """Solid must not report active when no surface mesh can be prepared."""
        window = _window(RenderResult.unavailable("No surface"))
        window.current_mesh = None

        window.apply_solid_phase_to_current_model()

        self.assertIsNone(window.current_solid_mesh)
        self.assertFalse(window.sticky_solid_phase_btn.checked)


def _window(render_result: RenderResult) -> MainWindowGenerationMixin:
    window = MainWindowGenerationMixin.__new__(MainWindowGenerationMixin)
    window.current_model = "surface-model"
    window.current_mesh = "surface-mesh"
    window.current_solid_mesh = None
    window.current_mode = "Normal"
    window.page_builder = None
    window.status = _Status()
    window.sticky_solid_phase_btn = _Button()
    window._prepare_current_mesh_for_render = lambda: render_result
    window.apply_render_settings = lambda reset_camera: None
    return window


class _Status:
    def __init__(self) -> None:
        self.text = ""

    def setText(self, text: str) -> None:
        self.text = text


class _Button:
    def __init__(self) -> None:
        self.checked = False
        self.blocked = False
        self.style = ""
        self.font_value = _Font()

    def blockSignals(self, blocked: bool) -> None:
        self.blocked = bool(blocked)

    def setChecked(self, checked: bool) -> None:
        self.checked = bool(checked)

    def setStyleSheet(self, style: str) -> None:
        self.style = style

    def font(self) -> "_Font":
        return self.font_value

    def setFont(self, font: "_Font") -> None:
        self.font_value = font


class _Font:
    def __init__(self) -> None:
        self.strikeout = False

    def setStrikeOut(self, enabled: bool) -> None:
        self.strikeout = bool(enabled)


if __name__ == "__main__":
    unittest.main()
