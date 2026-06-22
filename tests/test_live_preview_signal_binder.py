from __future__ import annotations

import ast
from pathlib import Path
import unittest


def source(relative_path: str) -> str:
    """Read a source file for boundary tests."""
    return Path(relative_path).read_text(encoding="utf-8")


def function_source(relative_path: str, name: str) -> str:
    """Return a function source segment from a Python file."""
    file_source = source(relative_path)
    tree = ast.parse(file_source)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(file_source, node) or ""
    return ""


class LivePreviewSignalBinderTest(unittest.TestCase):
    """Regression tests for centralized live preview signal binding."""

    def test_main_window_live_preview_uses_binder(self) -> None:
        """Main window must not own widget signal routing."""
        segment = function_source(
            "ui_components/main_window_generation_mixin.py",
            "register_live_preview_widget",
        )
        self.assertIn("self.live_preview_signal_binder.connect", segment)
        self.assertNotIn("textChanged.connect", segment)

    def test_region_live_preview_uses_binder(self) -> None:
        """Region Studio local preview must use the same signal binder."""
        segment = function_source(
            "ui_components/region_studio_generation_mixin.py",
            "_region_studio_connect_region_live_widget",
        )
        self.assertIn("self.app.live_preview_signal_binder.connect", segment)
        self.assertNotIn("valueChanged.connect", segment)

    def test_binder_owns_supported_widget_signals(self) -> None:
        """The signal binder must own all live preview widget signal routes."""
        binder_source = source("ui_components/live_preview_signal_binder.py")
        self.assertIn("textChanged.connect", binder_source)
        self.assertIn("toggled.connect", binder_source)
        self.assertIn("valueChanged.connect", binder_source)
        self.assertIn("currentTextChanged.connect", binder_source)


if __name__ == "__main__":
    unittest.main()
