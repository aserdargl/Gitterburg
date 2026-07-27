from pathlib import Path
import unittest

from constants import STICKY_ACTIONS_WIDTH


class NegativeButtonPlacementTests(unittest.TestCase):
    """Regression coverage for the top-row Negative action."""

    def test_negative_button_is_not_in_sticky_action_bar(self) -> None:
        """The removed lower placement must not return."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        self.assertNotIn("sticky_negative_btn", source)
        self.assertGreater(STICKY_ACTIONS_WIDTH, 0)

    def test_negative_checkbox_is_placed_below_page_title(self) -> None:
        """Every coordinate-enabled page must place Negative under its title."""
        source = Path("ui_components/mode_pages.py").read_text(encoding="utf-8")
        header_source = Path("ui_components/mode_page_core_mixin.py").read_text(encoding="utf-8")
        header = header_source.split("def _add_mode_page_header", 1)[1]
        selector = source.split("def _add_coordinate_selector", 1)[1]
        self.assertIn("self._add_coordinate_selector(layout, mode)", header)
        self.assertIn("selector_row_layout.addWidget(self._create_negative_toggle(mode))", selector)
        self.assertIn("toggle = QCheckBox(NEGATIVE_BUTTON_LABEL)", selector)

    def test_generate_reads_negative_checkbox_state(self) -> None:
        """Generate and Preview must consume the checked state centrally."""
        source = Path("ui_components/main_window_generation_mixin.py").read_text(encoding="utf-8")
        self.assertIn("negative = self._negative_generation_enabled(mode)", source)


if __name__ == "__main__":
    unittest.main()
