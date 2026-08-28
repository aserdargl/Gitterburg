from __future__ import annotations

from pathlib import Path
import unittest


class HybridNavigationWidthTest(unittest.TestCase):
    """Regression checks for feature-workbench navigation ownership."""

    def test_hybrid_does_not_restore_fixed_sub_tab_buttons(self) -> None:
        """Hybrid navigation must stay delegated to the feature workbench."""
        source = Path("ui_components/navigation.py").read_text(encoding="utf-8")

        self.assertIn("workbench.refresh_selection()", source)
        self.assertNotIn("SUB_TAB_WIDTH", source)
        self.assertNotIn("SUB_TAB_MODE_WIDTHS", source)


if __name__ == "__main__":
    unittest.main()
