from __future__ import annotations

from pathlib import Path
import unittest

from ui_components.navigation import (
    FUSION_BUTTON_SPACING,
    FUSION_GROUP_MARGIN,
    FUSION_GROUP_TAB_WIDTHS,
    FUSION_MATH_TAB_WIDTH,
    FUSION_SUB_TAB_SPACING,
    FUSION_TAB_WIDTH,
    MAIN_NAV_MARGIN,
    SUB_TABS_DISPLAY_CONTAINER_WIDTH,
)
from ui_components.main_window_startup_constants import (
    MAIN_WINDOW_LAYOUT_MARGIN,
    MAIN_WINDOW_MIN_WIDTH,
)
from mode_catalog import FUSION_GROUPS


class FusionNavigationLayoutTest(unittest.TestCase):
    """Regression checks for Fusion navigation button layout."""

    def test_mathematical_blending_buttons_use_single_row_compact_width(self) -> None:
        """Mathematical Blending buttons must be compact without row wrapping."""
        self.assertLess(FUSION_MATH_TAB_WIDTH, FUSION_TAB_WIDTH)
        self.assertEqual(
            FUSION_MATH_TAB_WIDTH,
            FUSION_GROUP_TAB_WIDTHS["Mathematical Blending"],
        )

    def test_fusion_navigation_does_not_restore_wrapped_rows(self) -> None:
        """Fusion groups must not return to the 4 plus 3 wrapped row layout."""
        source = Path("ui_components/navigation.py").read_text(encoding="utf-8")
        self.assertNotIn("_fusion_group_button_rows", source)
        self.assertNotIn("FUSION_GROUP_WRAP_THRESHOLD", source)
        self.assertIn("button = self._build_fusion_tab_button(mode, tab_width)", source)

    def test_fusion_navigation_budget_fits_minimum_window(self) -> None:
        """Fusion navigation must keep all groups visible without overlap."""
        available_width = MAIN_WINDOW_MIN_WIDTH - (2 * MAIN_WINDOW_LAYOUT_MARGIN) - (2 * MAIN_NAV_MARGIN)
        required_width = sum(self._fusion_group_width(group, modes) for group, modes in FUSION_GROUPS.items())
        required_width += SUB_TABS_DISPLAY_CONTAINER_WIDTH + (3 * FUSION_SUB_TAB_SPACING)

        self.assertLessEqual(required_width, available_width)

    @staticmethod
    def _fusion_group_width(group: str, modes: list[str]) -> int:
        tab_width = FUSION_GROUP_TAB_WIDTHS.get(group, FUSION_TAB_WIDTH)
        button_spacing = max(0, len(modes) - 1) * FUSION_BUTTON_SPACING
        return (len(modes) * tab_width) + button_spacing + (2 * FUSION_GROUP_MARGIN)


if __name__ == "__main__":
    unittest.main()
