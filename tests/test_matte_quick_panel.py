from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MAIN_WINDOW_LAYOUT = ROOT / "ui_components" / "main_window_layout.py"
MATTE_DIALOG = ROOT / "ui_components" / "matte_control_dialog.py"


class MatteQuickPanelTest(unittest.TestCase):
    """Regression checks for the quick matte control window."""

    def test_matte_control_uses_normal_dialog(self) -> None:
        """The quick matte slider must use a normal titled dialog."""
        source = MATTE_DIALOG.read_text(encoding="utf-8")
        self.assertIn("class MatteControlDialog(QDialog)", source)
        self.assertIn("setWindowTitle(MATTE_CONTROL_DIALOG_TITLE)", source)
        self.assertIn("QPushButton(MATTE_CONTROL_CLOSE_LABEL)", source)

    def test_old_tiny_embedded_slider_panel_does_not_return(self) -> None:
        """The old bare embedded slider panel must not return."""
        source = MAIN_WINDOW_LAYOUT.read_text(encoding="utf-8")
        self.assertIn("MatteControlDialog", source)
        self.assertNotIn("matte_quick_panel", source)
        self.assertNotIn("matte_quick_slider", source)
        self.assertNotIn("matte_quick_panel.setFixedSize(140, 25)", source)
        self.assertNotIn("self.matte_quick_button.hide()", source)


if __name__ == "__main__":
    unittest.main()
