from __future__ import annotations

from pathlib import Path
import unittest

from constants import MODEL_PREVIEW_POINT_BUDGET
from services.mesh_representation import DEFAULT_MESH_REPRESENTATION
from ui_components.main_window_state import MainWindowInitialState, apply_main_window_initial_state


class DummyWindow:
    """Small object that receives initial main window state."""


class MainWindowStateTest(unittest.TestCase):
    """Regression tests for extracted main window state defaults."""

    def test_initial_state_applies_preview_defaults(self) -> None:
        """Preview defaults must come from the extracted state object."""
        window = DummyWindow()
        apply_main_window_initial_state(window, MainWindowInitialState(), "2.0")

        self.assertEqual(MODEL_PREVIEW_POINT_BUDGET, window.preview_point_budget)
        self.assertEqual(10, window.cad_live_preview_mesh_points)

    def test_initial_state_uses_shared_mesh_representation_default(self) -> None:
        """Mesh representation must use the shared service contract."""
        window = DummyWindow()
        apply_main_window_initial_state(window, MainWindowInitialState(), "2.0")

        self.assertEqual(DEFAULT_MESH_REPRESENTATION, window.mesh_representation)

    def test_initial_state_uses_fresh_containers(self) -> None:
        """Each window must receive independent mutable containers."""
        first = DummyWindow()
        second = DummyWindow()
        apply_main_window_initial_state(first, MainWindowInitialState(), "2.0")
        apply_main_window_initial_state(second, MainWindowInitialState(), "2.0")

        first.inputs["mode"] = object()
        self.assertEqual({}, second.inputs)

    def test_main_ui_does_not_own_preview_default_assignments(self) -> None:
        """Preview default assignments must stay outside the main UI class."""
        source = Path("main_ui.py").read_text(encoding="utf-8")

        self.assertIn("apply_main_window_initial_state", source)
        self.assertNotIn("self.preview_point_budget = MODEL_PREVIEW_POINT_BUDGET", source)
        self.assertNotIn("self.mesh_quality_mid_points = 30", source)

    def test_main_ui_constructor_is_orchestration_only(self) -> None:
        """The main window constructor must delegate startup work to helpers."""
        source = Path("main_ui.py").read_text(encoding="utf-8")

        self.assertIn("self._initialize_main_window_state(initial_state)", source)
        self.assertIn("self._configure_window_shell()", source)
        self.assertNotIn("self.resize(1360, 880)", source)


if __name__ == "__main__":
    unittest.main()
