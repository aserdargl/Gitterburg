from __future__ import annotations

from pathlib import Path
import unittest

from constants import MODEL_PREVIEW_POINT_BUDGET
from services.mesh_representation import DEFAULT_MESH_REPRESENTATION
from ui_components.main_window_state import (
    MainWindowInitialState,
    apply_main_window_initial_state,
)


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

    def test_main_ui_does_not_own_preview_default_assignments(self):
        import ast

        tree = ast.parse(Path("main_ui.py").read_text(encoding="utf-8"))
        assigned = {
            node.attr
            for item in ast.walk(tree)
            if isinstance(item, ast.Assign)
            for target in item.targets
            for node in ast.walk(target)
            if isinstance(node, ast.Attribute)
        }
        self.assertTrue(
            {"preview_point_budget", "mesh_quality_mid_points"}.isdisjoint(assigned)
        )
        calls = {
            n.func.id
            for n in ast.walk(tree)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
        }
        self.assertIn("apply_main_window_initial_state", calls)

    def test_main_ui_constructor_is_orchestration_only(self):
        from main_ui import GitterburgApp
        from types import SimpleNamespace
        from unittest.mock import Mock, patch

        names = (
            "_initialize_main_window_state",
            "_initialize_theme_state",
            "_initialize_builders",
            "_initialize_mode_catalog",
            "_configure_preview_timers",
            "_configure_window_shell",
            "_build_main_layout",
            "_build_main_content",
            "_install_application_filters",
            "_finish_startup",
        )
        calls = []
        host = SimpleNamespace(
            **{
                name: Mock(
                    side_effect=lambda *args, name=name: calls.append((name, args))
                )
                for name in names
            }
        )
        initial = MainWindowInitialState()
        with patch("main_ui.install_text_selection"):
            GitterburgApp._initialize_application(host, initial)
        self.assertEqual(list(names), [name for name, args in calls])
        self.assertEqual((initial,), calls[0][1])


if __name__ == "__main__":
    unittest.main()
