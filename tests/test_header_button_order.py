from __future__ import annotations

from pathlib import Path
import unittest


class HeaderButtonOrderTest(unittest.TestCase):
    """Regression tests for header button ordering."""

    def test_about_button_is_before_science_button(self) -> None:
        """About must stay directly before Science in the Help menu."""
        source = Path("ui_components/workbench_toolbar.py").read_text(encoding="utf-8")
        block = source.split("def _build_help_menu", 1)[1]
        about_add = block.index('menu.addAction("About"')
        science_add = block.index('menu.addAction("Science"')
        self.assertLess(about_add, science_add)


if __name__ == "__main__":
    unittest.main()
