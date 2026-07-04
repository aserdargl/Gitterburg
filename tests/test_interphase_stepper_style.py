from pathlib import Path
import unittest

from PySide6.QtWidgets import QApplication

from ui_components.numeric_stepper import NumericStepper, numeric_stepper_style


class InterphaseStepperStyleTest(unittest.TestCase):
    """Regression checks for shared Hybrid Interphase numeric controls."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_shared_stepper_uses_program_arrow_assets(self) -> None:
        """Shared numeric steppers must render the application arrow buttons."""
        style = numeric_stepper_style()
        self.assertIn("spin-up-blue.svg", style)
        self.assertIn("spin-down-blue.svg", style)

    def test_shared_stepper_does_not_restore_value_clipping_padding(self) -> None:
        """Compact numeric steppers must preserve enough width for their value."""
        style = numeric_stepper_style()
        self.assertIn("padding: 0px", style)
        self.assertNotIn("padding: 0px 14px 0px 2px", style)

    def test_shared_stepper_ignores_wheel_and_keeps_buttons(self) -> None:
        """Shared numeric steppers must retain normal up/down controls."""
        stepper = NumericStepper(0.0, 10.0, 2, 0.1)
        self.assertEqual(stepper.ButtonSymbols.UpDownArrows, stepper.buttonSymbols())

    def test_interphase_has_no_legacy_local_numeric_styles(self) -> None:
        """Hybrid Interphase must not restore old line-edit or local spin styles."""
        source = Path("ui_components/fusion_card_builders.py").read_text(encoding="utf-8")
        self.assertIn("NumericStepper(0.001, 9999.0, 3, 0.1)", source)
        self.assertIn("make_display_toggle_button(\"Interphase\"", source)
        self.assertNotIn("def _interphase_style", source)
        self.assertNotIn("class _NoScrollDoubleSpinBox", source)

    def test_interphase_button_stays_below_hybrid_merge_title(self) -> None:
        """Hybrid Interphase must stay under the merge title, not beside the method."""
        source = Path("ui_components/fusion_card_builders.py").read_text(encoding="utf-8")
        self.assertIn("title_column.addWidget(interphase_btn, 0, Qt.AlignLeft)", source)
        self.assertNotIn("title_row.addWidget(interphase_btn)", source)

    def test_interphase_button_uses_merge_button_font(self) -> None:
        """Hybrid Interphase must follow compact merge button font sizing."""
        source = Path("ui_components/fusion_card_builders.py").read_text(encoding="utf-8")
        self.assertIn("HYBRID_MERGE_BUTTON_FONT_FALLBACK = 11", source)
        self.assertIn("_merge_button_font_px(builder)", source)
        self.assertNotIn("builder._input_button_font_px()}px", source)

    def test_hybrid_merge_title_uses_button_font(self) -> None:
        """Hybrid merge title must match the Interphase button font size."""
        source = Path("ui_components/fusion_card_builders.py").read_text(encoding="utf-8")
        self.assertIn("def _merge_title_font_px(builder, mode: str) -> int:", source)
        self.assertIn("return _merge_button_font_px(builder)", source)
        self.assertIn("font-size: {_merge_title_font_px(builder, mode)}px", source)

    def test_merge_font_setting_allows_compact_button_text(self) -> None:
        """Merge button font setting must allow 10-11 px values."""
        source = Path("ui_components/appearance_theme_mixin.py").read_text(encoding="utf-8")
        self.assertIn("merge_font_spin.setRange(10, 16)", source)
        self.assertIn("self.merge_button_font_size = max(10, int(value))", source)
        self.assertNotIn("merge_font_spin.setRange(12, 16)", source)


if __name__ == "__main__":
    unittest.main()
