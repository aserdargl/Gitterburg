from __future__ import annotations

from pathlib import Path
import unittest

from constants import ACTION_BUTTON_HEIGHT, STICKY_ACTION_BUTTON_WIDTH, STICKY_ACTIONS_WIDTH


class StickyActionLayoutTest(unittest.TestCase):
    """Regression tests for the sticky Generate/Preview/Export action row."""

    def test_sticky_action_row_has_room_for_four_buttons(self) -> None:
        """Sticky actions must not overlap inside their fixed row width."""
        button_count = 4
        spacing_count = 3
        spacing_px = 5
        required_width = button_count * STICKY_ACTION_BUTTON_WIDTH + spacing_count * spacing_px
        self.assertGreaterEqual(STICKY_ACTIONS_WIDTH, required_width)

    def test_sticky_buttons_use_shared_width_constant(self) -> None:
        """Sticky action buttons must not return to hardcoded 90px widths."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        self.assertIn("STICKY_ACTION_BUTTON_WIDTH", source)
        self.assertNotIn("button.setFixedSize(90, ACTION_BUTTON_HEIGHT)", source)
        self.assertGreaterEqual(ACTION_BUTTON_HEIGHT, 30)

    def test_export_button_label_is_short(self) -> None:
        """Sticky export action must use the short Export label."""
        source = Path("localization.py").read_text(encoding="utf-8")
        self.assertIn('"save_stl": "Export"', source)
        self.assertNotIn('"save_stl": "Export Mesh"', source)

    def test_status_bar_text_is_selectable(self) -> None:
        """Bottom status text must remain selectable for copying messages."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        self.assertIn("Qt.TextInteractionFlag.TextSelectableByMouse", source)
        self.assertIn("Qt.TextInteractionFlag.TextSelectableByKeyboard", source)
        self.assertIn("self.status.setFocusPolicy(Qt.FocusPolicy.ClickFocus)", source)
        self.assertIn("self.status.setCursor(Qt.CursorShape.IBeamCursor)", source)


if __name__ == "__main__":
    unittest.main()
