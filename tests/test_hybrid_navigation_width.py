from __future__ import annotations

import unittest

from ui_components.navigation import SUB_TAB_MODE_WIDTHS, SUB_TAB_WIDTH


class HybridNavigationWidthTest(unittest.TestCase):
    """Regression checks for the Hybrid navigation tab width."""

    def test_hybrid_tab_is_narrower_than_standard_tabs(self) -> None:
        """Hybrid must keep its compact width instead of reverting to the default."""
        self.assertLess(SUB_TAB_MODE_WIDTHS["Hybrid"], SUB_TAB_WIDTH)


if __name__ == "__main__":
    unittest.main()

