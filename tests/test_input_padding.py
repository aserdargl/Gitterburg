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

    def test_dropdown_right_padding_is_zero_in_shared_styles(self) -> None:
        """Shared QComboBox styles must keep left padding and zero right padding."""
        styles_source = Path("styles.py").read_text(encoding="utf-8")
        form_source = Path("ui_components/main_window_form_mixin.py").read_text(encoding="utf-8")
        fields_source = Path("ui_components/mode_page_fields_mixin.py").read_text(encoding="utf-8")
        sticky_bar_source = Path("ui_components/sticky_actions_bar_constants.py").read_text(encoding="utf-8")
        ui_edit_source = Path("ui_components/ui_edit_mixin.py").read_text(encoding="utf-8")
        inspector_source = Path("ui_components/ui_edit_inspector_mixin.py").read_text(encoding="utf-8")
        global_combo_block = styles_source[styles_source.index("QComboBox {{"):styles_source.index("QComboBox::item {{")]
        section_combo_block = styles_source[
            styles_source.rindex("QComboBox {{", 0, styles_source.index("QDoubleSpinBox {{")):
            styles_source.index("QDoubleSpinBox {{")
        ]
        form_combo_block = form_source[
            form_source.index("def _global_dropdown_style"):
            form_source.index("def _global_line_edit_style")
        ]

        self.assertIn("padding: 2px 0px 2px 6px;", global_combo_block)
        self.assertIn("padding: 4px 0px 4px 10px;", section_combo_block)
        self.assertIn("padding: 2px 0px 2px 6px;", form_combo_block)
        self.assertIn("padding: 0px 0px 0px 2px;", fields_source)
        self.assertIn("padding: 0px 0px 0px 2px;", sticky_bar_source)
        self.assertIn("padding-right: 0px;", ui_edit_source)
        self.assertIn("padding: 2px 0px 2px 5px;", inspector_source)
        self.assertNotIn("QLineEdit, QComboBox, QPlainTextEdit", styles_source)
        self.assertNotIn("padding: 2px 20px 2px 6px;", styles_source + form_source)
        self.assertNotIn("padding: 0px 2px;", fields_source + sticky_bar_source)
        self.assertNotIn("padding: 2px 24px 2px 6px;", ui_edit_source)
        self.assertNotIn("QLineEdit, QSpinBox, QComboBox", inspector_source)


if __name__ == "__main__":
    unittest.main()
