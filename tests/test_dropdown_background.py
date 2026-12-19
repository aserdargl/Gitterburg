import unittest

from constants import DROPDOWN_BACKGROUND
from styles import get_global_stylesheet, get_section_advanced_stylesheet
from ui_components.core_layer_volume_controls import _shape_combo_style
from ui_components.dropdown_styles import standard_dropdown_popup_style


class DropdownBackgroundTest(unittest.TestCase):
    """Protect closed controls and the compact GraphCalc popup separately."""

    def test_global_dropdown_keeps_its_fill_and_popup_uses_graphcalc_surface(self) -> None:
        """The popup uses the reference surface and compact, transparent rows."""
        global_style = get_global_stylesheet()
        popup_style = standard_dropdown_popup_style()

        self.assertIn(f"background: {DROPDOWN_BACKGROUND} !important", global_style)
        self.assertIn("background: #FFFFFF", popup_style)
        self.assertIn("border-left-color: #2563EB", popup_style)
        self.assertIn("background: transparent", popup_style)
        self.assertIn("padding: 2px; margin: 0px", popup_style)

    def test_specialized_dropdowns_do_not_restore_tinted_backgrounds(self) -> None:
        """Section combos use the GraphCalc field and core-volume keeps the app fill."""
        section_style = get_section_advanced_stylesheet()

        self.assertIn(
            "QComboBox {\n            background: #FFFFFF;",
            section_style,
        )
        self.assertIn(f"background: {DROPDOWN_BACKGROUND};", _shape_combo_style())
        self.assertNotIn("background: #F8F6EE", _shape_combo_style())


if __name__ == "__main__":
    unittest.main()

