from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class TooltipReadabilityTest(unittest.TestCase):
    """Regression checks for readable mouse-over explanations."""

    def test_tooltip_filter_handles_all_widgets_not_only_labels(self) -> None:
        """Input and dropdown tooltips must not fall back to native dark tooltip rendering."""
        source = (ROOT / "ui_components" / "app_bootstrap_components.py").read_text(encoding="utf-8")

        self.assertIn("from PySide6.QtWidgets import QLabel, QDialog, QSizePolicy, QWidget", source)
        self.assertIn("event.type() == QEvent.Type.ToolTip and isinstance(obj, QWidget)", source)
        self.assertNotIn("event.type() == QEvent.Type.ToolTip and isinstance(obj, QLabel)", source)
        self.assertIn("def _show_tooltip(self, obj: QWidget, event, text: str) -> None:", source)

    def test_tooltip_palette_is_forced_to_light_readable_colors(self) -> None:
        """The shared tooltip rule must keep a light background and dark readable text."""
        source = (ROOT / "tooltip_style.py").read_text(encoding="utf-8")
        constants = (ROOT / "constants.py").read_text(encoding="utf-8")

        self.assertIn('TOOLTIP_BACKGROUND = "#FFFFFF"', constants)
        self.assertIn('TOOLTIP_TEXT = "#000000"', constants)
        self.assertIn("QPalette.ColorRole.ToolTipBase", source)
        self.assertIn("QPalette.ColorRole.ToolTipText", source)


if __name__ == "__main__":
    unittest.main()

