from __future__ import annotations

from pathlib import Path
import unittest


class HybridNavigationWidthTest(unittest.TestCase):
    """Regression checks for native sub-tab sizing behavior."""

    def test_hybrid_does_not_restore_fixed_sub_tab_buttons(self) -> None:
        """Sub-tabs must remain content-sized and expose overflow controls."""
        source = Path("ui_components/navigation.py").read_text(encoding="utf-8")

        self.assertIn("QTabBar", source)
        self.assertIn("bar.setExpanding(False)", source)
        self.assertIn("bar.setUsesScrollButtons(True)", source)
        self.assertNotIn("SUB_TAB_WIDTH", source)
        self.assertNotIn("SUB_TAB_MODE_WIDTHS", source)


if __name__ == "__main__":
    unittest.main()
