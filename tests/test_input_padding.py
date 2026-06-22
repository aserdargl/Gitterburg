from __future__ import annotations

from pathlib import Path
import unittest


class InputPaddingTest(unittest.TestCase):
    """Regression checks for compact input box padding."""

    def test_global_line_edit_padding_is_zero(self) -> None:
        """Global QLineEdit inputs must keep zero internal padding."""
        source = Path("ui_components/main_window_form_mixin.py").read_text(encoding="utf-8")
        block = source[source.index("def _global_line_edit_style"):source.index("def _global_spinbox_style")]

        self.assertIn("border-radius: 4px; padding: 0px; font-size: 10pt;", block)
        self.assertNotIn("border-radius: 4px; padding: 0px 10px; font-size: 10pt;", block)

    def test_app_stylesheet_line_edit_padding_is_zero(self) -> None:
        """App-level QLineEdit stylesheet must not restore old padding."""
        source = Path("styles.py").read_text(encoding="utf-8")
        line_edit_block = source[source.index("QLineEdit {{"):source.index("QLineEdit:focus {{")]

        self.assertIn("padding: 0px;", line_edit_block)


if __name__ == "__main__":
    unittest.main()
