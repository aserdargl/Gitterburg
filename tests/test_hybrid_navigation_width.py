from __future__ import annotations

import unittest
from pathlib import Path

from ui_components.navigation import SUB_TAB_WIDTH


class HybridNavigationWidthTest(unittest.TestCase):
    """Regression checks for the shared sub-tab width policy."""

    def test_hybrid_uses_shared_sub_tab_width(self) -> None:
        """Hybrid must not restore the removed mode-specific width fallback."""
        source = Path("ui_components/navigation.py").read_text(encoding="utf-8")

        self.assertGreater(SUB_TAB_WIDTH, 0)
        self.assertIn("button.setFixedSize(SUB_TAB_WIDTH, SUB_TAB_HEIGHT)", source)
        self.assertNotIn("SUB_TAB_MODE_WIDTHS", source)


if __name__ == "__main__":
    unittest.main()
