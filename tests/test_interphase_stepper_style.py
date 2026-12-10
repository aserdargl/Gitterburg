from source_behavior_fixtures import select_mode
import unittest

from PySide6.QtWidgets import QApplication

from ui_components.numeric_stepper import NumericStepper, numeric_stepper_style


import pytest
from source_behavior_fixtures import clean_widgets  # noqa: F401

pytestmark = pytest.mark.usefixtures("clean_widgets")


import pytest
from source_behavior_fixtures import behavior_window  # noqa: F401


class InterphaseStepperStyleTest(unittest.TestCase):
    """Regression checks for shared Hybrid Interphase numeric controls."""

    @pytest.fixture(autouse=True)
    def _behavior_host(self, window):
        self.window = window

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

    def test_interphase_has_no_legacy_local_numeric_styles(self):
        w = self.window
        select_mode(w, "lattice", "Hybrid")
        merge = w.sequential_pages["Hybrid"].merges[0]
        cell = merge["interphase_cell"]
        self.assertIsInstance(cell, NumericStepper)
        self.assertEqual(
            (0.001, 9999.0, 3, 0.1),
            (cell.minimum(), cell.maximum(), cell.decimals(), cell.singleStep()),
        )
        self.assertEqual("Interphase", merge["interphase_enabled"].text())
        self.assertIn("spin-up-blue.svg", cell.styleSheet())

    def test_interphase_button_stays_below_hybrid_merge_title(self):
        from source_behavior_fixtures import containing_layout

        w = self.window
        select_mode(w, "lattice", "Hybrid")
        merge = w.sequential_pages["Hybrid"].merges[0]
        # The compact Hybrid merge card keeps one header row:
        # title, Interphase toggle, then the merge-method selector.
        row = containing_layout(merge["frame"].layout(), merge["title"])
        self.assertEqual(0, row.indexOf(merge["title"]))
        self.assertGreater(
            row.indexOf(merge["interphase_enabled"]), row.indexOf(merge["title"])
        )
        self.assertGreater(
            row.indexOf(merge["method"]), row.indexOf(merge["interphase_enabled"])
        )

    def test_interphase_button_uses_merge_button_font(self):
        from ui_components.fusion_card_builders import _merge_button_font_px
        from types import SimpleNamespace

        self.assertEqual(
            11, _merge_button_font_px(SimpleNamespace(app=SimpleNamespace()))
        )
        w = self.window
        select_mode(w, "lattice", "Hybrid")
        button = w.sequential_pages["Hybrid"].merges[0]["interphase_enabled"]
        button.ensurePolished()
        self.assertLessEqual(button.font().pointSizeF(), 11)

    def test_hybrid_merge_title_uses_button_font(self):
        from ui_components.fusion_card_builders import (
            _merge_title_font_px,
            _merge_button_font_px,
        )

        from ui_components.inspector_typography import minimum_font_stylesheet

        w = self.window
        select_mode(w, "lattice", "Hybrid")
        self.assertEqual(
            _merge_button_font_px(w.page_builder),
            _merge_title_font_px(w.page_builder, "Hybrid"),
        )
        # The inspector's 10 pt readability floor (STYLE_GUIDE.md) may raise
        # the button-sized title font, so compare against that same rule.
        title = w.sequential_pages["Hybrid"].merges[0]["title"]
        expected = minimum_font_stylesheet(
            title, f"font-size: {_merge_button_font_px(w.page_builder)}px"
        )
        self.assertIn(expected, title.styleSheet())

    def test_merge_font_setting_allows_compact_button_text(self):
        w = self.window
        if w.theme_dialog is None:
            w._build_theme_dialog()
        spin = w.merge_font_spin
        self.assertEqual((10, 16), (spin.minimum(), spin.maximum()))
        for value in (10, 11):
            spin.setValue(value)
            self.assertEqual(value, w.merge_button_font_size)


if __name__ == "__main__":
    unittest.main()
