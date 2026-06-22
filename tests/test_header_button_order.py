from __future__ import annotations

from pathlib import Path
import unittest


class HeaderButtonOrderTest(unittest.TestCase):
    """Regression tests for header button ordering."""

    def test_about_button_is_before_science_button(self) -> None:
        """About must stay directly before Science in the header layout."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        about_add = source.index("layout.addWidget(self.btn_about)")
        science_add = source.index("layout.addWidget(self.btn_academics)")
        self.assertLess(about_add, science_add)


if __name__ == "__main__":
    unittest.main()
