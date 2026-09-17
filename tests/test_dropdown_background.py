import unittest

from constants import DROPDOWN_BACKGROUND
from styles import get_global_stylesheet, get_section_advanced_stylesheet
from ui_components.core_layer_volume_controls import _shape_combo_style
from ui_components.dropdown_styles import standard_dropdown_popup_style


class DropdownBackgroundTest(unittest.TestCase):
    """Protect the shared white dropdown interior rule."""

    def test_global_dropdown_and_popup_interiors_are_white(self) -> None:
        """Global controls, popup viewports, and popup items must be white."""
        global_style = get_global_stylesheet()
        popup_style = standard_dropdown_popup_style()

        self.assertIn(f"background: {DROPDOWN_BACKGROUND} !important", global_style)
        self.assertIn(f"viewport {{ background: {DROPDOWN_BACKGROUND}; }}", popup_style)
        self.assertIn(f"item {{ background: {DROPDOWN_BACKGROUND};", popup_style)

    def test_specialized_dropdowns_do_not_restore_tinted_backgrounds(self) -> None:
        """Specialized section and core-volume combos must keep the shared white fill."""
        section_style = get_section_advanced_stylesheet()

        self.assertIn(
            f"QComboBox#sectionAdvancedSampleCombo {{\n            background: {DROPDOWN_BACKGROUND};",
            section_style,
        )
        self.assertIn(f"background: {DROPDOWN_BACKGROUND};", _shape_combo_style())
        self.assertNotIn("background: #F8F6EE", _shape_combo_style())


if __name__ == "__main__":
    unittest.main()

