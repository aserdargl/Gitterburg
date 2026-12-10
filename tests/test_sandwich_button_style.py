import unittest

from constants import C_BTN_BLUE, SANDWICH_BUTTON_ACTIVE_TEXT, SANDWICH_BUTTON_INACTIVE_TEXT
from ui_components.button_styles import sandwich_toggle_button_style


class SandwichButtonStyleTest(unittest.TestCase):
    """Protect Sandwich toggle text contrast in both states."""

    def test_inactive_text_is_black(self) -> None:
        """The unselected white button must use black text."""
        style = sandwich_toggle_button_style(False, 10)

        self.assertIn(f"color: {SANDWICH_BUTTON_INACTIVE_TEXT}", style)

    def test_active_text_stays_white_on_blue(self) -> None:
        """The selected blue button must retain white text."""
        style = sandwich_toggle_button_style(True, 10)

        self.assertIn(f"background: {C_BTN_BLUE}", style)
        self.assertIn(f"color: {SANDWICH_BUTTON_ACTIVE_TEXT}", style)


if __name__ == "__main__":
    unittest.main()

