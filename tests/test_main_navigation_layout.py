from __future__ import annotations

import unittest

from mode_catalog import MAIN_TABS
from ui_components.main_window_startup_constants import (
    MAIN_WINDOW_LAYOUT_MARGIN,
    MAIN_WINDOW_MIN_WIDTH,
)
from ui_components.navigation import (
    MAIN_NAV_ACTION_WIDTHS,
    MAIN_NAV_MARGIN,
    MAIN_NAV_SPACING,
    MAIN_TAB_WIDTH,
)


class MainNavigationLayoutTest(unittest.TestCase):
    """Regression checks for minimum-width main navigation layout."""

    def test_main_navigation_button_budget_fits_minimum_window(self) -> None:
        """Main navigation buttons must not overlap at the app minimum width."""
        widget_count = len(MAIN_TABS) + len(MAIN_NAV_ACTION_WIDTHS)
        available_width = MAIN_WINDOW_MIN_WIDTH - (2 * MAIN_WINDOW_LAYOUT_MARGIN) - (2 * MAIN_NAV_MARGIN)
        required_width = (len(MAIN_TABS) * MAIN_TAB_WIDTH) + sum(MAIN_NAV_ACTION_WIDTHS.values())
        required_width += widget_count * MAIN_NAV_SPACING

        self.assertLessEqual(required_width, available_width)


if __name__ == "__main__":
    unittest.main()
