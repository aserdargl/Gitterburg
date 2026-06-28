from __future__ import annotations

from pathlib import Path
import unittest

from constants import (
    ACTION_BUTTON_HEIGHT,
    MESH_UNIT_COMBO_WIDTH,
    STICKY_ACTIONS_BOTTOM_GAP,
    STICKY_ACTIONS_DIVIDER_HEIGHT,
    STICKY_ACTIONS_SIDE_GAP,
    STICKY_ACTIONS_TOP_GAP,
    STICKY_AUTO_MESH_BUTTON_TEXT,
    STICKY_AUTO_MESH_BUTTON_WIDTH,
    STICKY_ACTION_BUTTON_WIDTH,
    STICKY_ACTIONS_WIDTH,
    STICKY_CAD_MESH_BUTTON_WIDTH,
)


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

    def test_mesh_unit_dropdown_uses_compact_shared_width(self) -> None:
        """Mesh unit selectors must not return to the old wide local value."""
        sticky_source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        form_source = Path("ui_components/mode_page_fields_mixin.py").read_text(encoding="utf-8")

        self.assertLessEqual(MESH_UNIT_COMBO_WIDTH, 32)
        self.assertIn("MESH_UNIT_COMBO_WIDTH", sticky_source)
        self.assertIn("MESH_UNIT_COMBO_WIDTH", form_source)
        self.assertIn("MESH_UNIT_COMBO_COMPACT_PROPERTY", sticky_source)
        self.assertIn("MESH_UNIT_COMBO_COMPACT_PROPERTY", form_source)
        self.assertNotIn("setFixedSize(54, 24)", sticky_source)
        self.assertNotIn("setFixedWidth(54)", form_source)

    def test_cad_mesh_toggle_keeps_compact_header_label(self) -> None:
        """CAD mesh toggle must not reintroduce long text that overlaps the header."""
        source = Path("ui_components/main_window_mode_state_mixin.py").read_text(encoding="utf-8")
        block = source.split("def _style_sticky_cad_mesh_button", 1)[1].split("def apply_sticky_mesh_to_cad_regions", 1)[0]

        self.assertLessEqual(STICKY_CAD_MESH_BUTTON_WIDTH, 44)
        self.assertIn('button.setText("Mesh")', block)
        self.assertNotIn("General Mesh ON", block)
        self.assertNotIn("General Mesh OFF", block)

    def test_sticky_header_starts_with_auto_mesh_without_actions_label(self) -> None:
        """Auto Mesh must align with Generate at the left edge of the sticky bar."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        block = source.split("def _build_sticky_actions_bar", 1)[1].split("def build_right_panel", 1)[0]

        self.assertNotIn("sticky_actions_title", block)
        self.assertNotIn('PAGE_TITLES["EN"]["actions"]', block)
        self.assertEqual("Auto Mesh", STICKY_AUTO_MESH_BUTTON_TEXT)
        self.assertIn("STICKY_AUTO_MESH_BUTTON_TEXT", block)
        self.assertIn("STICKY_AUTO_MESH_BUTTON_WIDTH", block)
        self.assertGreaterEqual(STICKY_AUTO_MESH_BUTTON_WIDTH, 86)
        self.assertLess(block.index("self.sticky_mesh_auto_btn"), block.index("self.sticky_cad_mesh_btn"))
        self.assertLess(block.index("self.sticky_mesh_auto_btn"), block.index("header_row.addStretch(1)"))
        self.assertGreaterEqual(STICKY_ACTIONS_SIDE_GAP, 12)
        self.assertIn("STICKY_ACTIONS_SIDE_GAP", block)

    def test_sticky_actions_divider_sits_above_auto_mesh_row(self) -> None:
        """A thin divider must separate mode content from the sticky action controls."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        block = source.split("def _build_sticky_actions_bar", 1)[1].split("def build_right_panel", 1)[0]

        self.assertIn('divider.setObjectName("StickyActionsDivider")', block)
        self.assertIn("STICKY_ACTIONS_DIVIDER_HEIGHT", block)
        self.assertIn("outer.addWidget(divider)", block)
        self.assertIn("outer.setSpacing(0)", block)
        self.assertIn("outer.addSpacing(STICKY_ACTIONS_TOP_GAP)", block)
        self.assertEqual(1, STICKY_ACTIONS_DIVIDER_HEIGHT)
        self.assertEqual(8, STICKY_ACTIONS_TOP_GAP)
        self.assertLess(block.index("outer.addWidget(divider)"), block.index("header_widget = QWidget()"))
        self.assertLess(block.index("outer.addWidget(divider)"), block.index("outer.addSpacing(STICKY_ACTIONS_TOP_GAP)"))
        self.assertLess(block.index("outer.addSpacing(STICKY_ACTIONS_TOP_GAP)"), block.index("self.sticky_mesh_auto_btn"))
        self.assertLess(block.index("outer.addWidget(header_widget"), block.rindex("outer.addSpacing(6)"))
        self.assertLess(block.rindex("outer.addSpacing(6)"), block.index("actions_row = QWidget()"))

    def test_sticky_action_bottom_gap_is_five_pixels(self) -> None:
        """Generate row must keep five pixels above the lower panel edge."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")

        self.assertEqual(10, STICKY_ACTIONS_BOTTOM_GAP)
        self.assertIn("layout.setContentsMargins(0, 0, 0, 0)", source)
        self.assertIn(
            "STICKY_ACTIONS_SIDE_GAP, 0, 0, STICKY_ACTIONS_BOTTOM_GAP",
            source,
        )

    def test_sticky_auto_mesh_text_is_reapplied_during_state_sync(self) -> None:
        """Sticky Auto Mesh label must not fall back to the old short Auto text."""
        source = Path("ui_components/main_window_mode_state_mixin.py").read_text(encoding="utf-8")
        block = source.split("def _style_sticky_mesh_auto_button", 1)[1].split("def _sandwich_values", 1)[0]

        self.assertIn("button.setText(STICKY_AUTO_MESH_BUTTON_TEXT)", block)

    def test_sticky_mesh_label_is_compact(self) -> None:
        """Sticky mesh label must stay compact beside the unit dropdown."""
        layout_source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        language_source = Path("ui_components/main_window_language_audio_mixin.py").read_text(encoding="utf-8")

        self.assertIn('self.sticky_mesh_label = QLabel("Mesh")', layout_source)
        self.assertIn('self.sticky_mesh_label.setText("Mesh")', language_source)
        self.assertNotIn('self.sticky_mesh_label = QLabel("Mesh Spacing")', layout_source)
        self.assertNotIn('sticky_mesh_label.setText(field_labels.get("Mesh Spacing"', language_source)

    def test_status_bar_text_is_selectable(self) -> None:
        """Bottom status text must remain selectable for copying messages."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        self.assertIn("Qt.TextInteractionFlag.TextSelectableByMouse", source)
        self.assertIn("Qt.TextInteractionFlag.TextSelectableByKeyboard", source)
        self.assertIn("self.status.setFocusPolicy(Qt.FocusPolicy.ClickFocus)", source)
        self.assertIn("self.status.setCursor(Qt.CursorShape.IBeamCursor)", source)

    def test_status_message_button_precedes_sound_button(self) -> None:
        """Full-message access must stay immediately left of the sound control."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        status_button = source.index("layout.addWidget(self.status_message_button)")
        sound_button = source.index("layout.addWidget(self.sound_button)")
        self.assertLess(status_button, sound_button)
        self.assertIn("show_status_message(self, self.status.text())", source)


if __name__ == "__main__":
    unittest.main()
