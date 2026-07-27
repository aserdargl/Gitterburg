from __future__ import annotations

import unittest
from pathlib import Path

from mode_catalog import MAIN_TABS
from services.application_edition_policy import available_main_tabs
from ui_components.main_window_startup_constants import (
    MAIN_WINDOW_LAYOUT_MARGIN,
    MAIN_WINDOW_MIN_WIDTH,
)
from ui_components.navigation import (
    MAIN_NAV_ACTION_SEPARATOR_WIDTH,
    MAIN_NAV_ACTION_WIDTHS,
    MAIN_NAV_MARGIN,
    MAIN_NAV_SPACING,
    MAIN_TAB_WIDTH,
)


class MainNavigationLayoutTest(unittest.TestCase):
    """Regression checks for minimum-width main navigation layout."""

    def test_main_navigation_button_budget_fits_minimum_window(self) -> None:
        """Main navigation buttons must not overlap at the app minimum width."""
        public_main_tabs = available_main_tabs(MAIN_TABS)
        widget_count = len(public_main_tabs) + len(MAIN_NAV_ACTION_WIDTHS) + 1
        available_width = MAIN_WINDOW_MIN_WIDTH - (2 * MAIN_WINDOW_LAYOUT_MARGIN) - (2 * MAIN_NAV_MARGIN)
        required_width = (
            (len(public_main_tabs) * MAIN_TAB_WIDTH)
            + MAIN_NAV_ACTION_SEPARATOR_WIDTH
            + sum(MAIN_NAV_ACTION_WIDTHS.values())
        )
        required_width += widget_count * MAIN_NAV_SPACING

        self.assertLessEqual(required_width, available_width)

    def test_main_navigation_keeps_separator_before_open_action(self) -> None:
        """The utility actions remain visually separated from the 3D tab."""
        source = Path("ui_components/navigation.py").read_text(encoding="utf-8")
        separator_index = source.index("action_separator = QLabel(MAIN_NAV_ACTION_SEPARATOR_TEXT)")
        open_index = source.index("(self.app.btn_open_project, MAIN_NAV_ACTION_WIDTHS[\"open_project\"])")

        self.assertLess(separator_index, open_index)


if __name__ == "__main__":
    unittest.main()
