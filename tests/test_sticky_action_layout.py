from __future__ import annotations

from pathlib import Path
import unittest

from constants import (
    ACTION_BUTTON_HEIGHT,
    MESH_UNIT_COMBO_WIDTH,
    STICKY_ACTIONS_BOTTOM_GAP,
    STICKY_ACTIONS_DIVIDER_HEIGHT,
    STICKY_ACTIONS_HEADER_SPACING,
    STICKY_ACTIONS_SIDE_GAP,
    STICKY_ACTIONS_TOP_GAP,
    STICKY_AUTO_MESH_BUTTON_TEXT,
    STICKY_AUTO_MESH_BUTTON_WIDTH,
    STICKY_ACTION_BUTTON_WIDTH,
    STICKY_ACTIONS_WIDTH,
    STICKY_CAD_MESH_BUTTON_WIDTH,
    STICKY_GENERATE_ALL_BUTTON_TEXT,
    STICKY_MESH_INPUT_WIDTH,
    TWIST_SOLID_BUTTON_WIDTH,
    TWIST_SOLID_BUTTON_HEIGHT,
)
from services.solid_phase_mesh_quality_constants import SOLID_PHASE_BUTTON_TEXT
from ui_components.sticky_actions_bar_constants import (
    STICKY_ACTION_ROW_SPACING,
    STICKY_CAD_MESH_BUTTON_TEXT,
    STICKY_DIVIDER_OBJECT_NAME,
    STICKY_HEADER_BOTTOM_SPACING,
    STICKY_MESH_LABEL_TEXT,
)


class StickyActionLayoutTest(unittest.TestCase):
    """Regression tests for the sticky Generate/Preview/Export action row."""

    def test_sticky_action_row_has_room_for_four_buttons(self) -> None:
        """Sticky actions must not overlap inside their fixed row width."""
        button_count = 4
        spacing_count = 3
        required_width = button_count * STICKY_ACTION_BUTTON_WIDTH + spacing_count * STICKY_ACTION_ROW_SPACING
        self.assertGreaterEqual(STICKY_ACTIONS_WIDTH, required_width)

    def test_sticky_buttons_use_shared_width_constant(self) -> None:
        """Sticky action buttons must not return to hardcoded 90px widths."""
        source = _source("ui_components/sticky_actions_bar.py")
        self.assertIn("STICKY_ACTION_BUTTON_WIDTH", source)
        self.assertNotIn("button.setFixedSize(90, ACTION_BUTTON_HEIGHT)", source)
        self.assertGreaterEqual(ACTION_BUTTON_HEIGHT, 30)

    def test_export_button_label_is_short(self) -> None:
        """Sticky export action must use the short Export label."""
        source = Path("localization.py").read_text(encoding="utf-8")
        self.assertIn('"save_stl": "Export"', source)
        self.assertNotIn('"save_stl": "Export Mesh"', source)

    def test_solid_lives_beside_twist_without_mesh_edges(self) -> None:
        """Solid must stay in Twist while mesh-line control moves to Display."""
        twist_source = Path("ui_components/mode_page_variant_mixin.py").read_text(encoding="utf-8")
        menu_source = Path("ui_components/parameter_menu_group.py").read_text(encoding="utf-8")
        layout_source = _source("ui_components/main_window_layout.py") + _source("ui_components/sticky_actions_bar.py")

        self.assertEqual("Solid", SOLID_PHASE_BUTTON_TEXT)
        self.assertIn('create_parameter_menu_group("Twist", actions=self._build_twist_header_actions())', twist_source)
        self.assertIn("self._make_twist_solid_phase_button()", twist_source)
        self.assertNotIn("_make_twist_mesh_edges_button", twist_source)
        self.assertNotIn("surface_mesh_edge_buttons", twist_source)
        self.assertIn("solid_phase_buttons", twist_source)
        self.assertIn("actions: Sequence[QWidget] | None = None", menu_source)
        self.assertIn("for action in actions:", menu_source)
        self.assertNotIn("self.sticky_solid_phase_btn = QPushButton", layout_source)
        self.assertEqual(STICKY_ACTION_BUTTON_WIDTH, TWIST_SOLID_BUTTON_WIDTH)
        self.assertEqual(24, TWIST_SOLID_BUTTON_HEIGHT)
        self.assertEqual(2, STICKY_ACTIONS_HEADER_SPACING)
        self.assertEqual(54, STICKY_MESH_INPUT_WIDTH)

    def test_solid_phase_right_click_path_stays_removed(self) -> None:
        """Generate right-click must not restore the old Solid path."""
        source = _source("ui_components/main_window_layout.py") + _source("ui_components/sticky_actions_bar.py")

        self.assertNotIn("QAction", source)
        self.assertNotIn("ActionsContextMenu", source)
        self.assertNotIn("self.sticky_generate_btn.addAction", source)
        self.assertNotIn("_show_generate_context_menu", source)

    def test_mesh_unit_dropdown_uses_compact_shared_width(self) -> None:
        """Mesh unit selectors must not return to the old wide local value."""
        sticky_source = _source("ui_components/sticky_actions_bar.py")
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

    def test_sticky_header_puts_auto_mesh_after_mesh_input(self) -> None:
        """Auto Mesh must stay after the mesh input instead of returning before it."""
        source = _source("ui_components/sticky_actions_bar.py")
        block = source.split("def _add_header_row", 1)[1].split("def _row_widget", 1)[0]

        self.assertNotIn("sticky_actions_title", block)
        self.assertNotIn('PAGE_TITLES["EN"]["actions"]', block)
        self.assertEqual("Auto Mesh", STICKY_AUTO_MESH_BUTTON_TEXT)
        self.assertIn("STICKY_AUTO_MESH_BUTTON_TEXT", source)
        self.assertIn("STICKY_AUTO_MESH_BUTTON_WIDTH", source)
        self.assertEqual(STICKY_ACTION_BUTTON_WIDTH, STICKY_AUTO_MESH_BUTTON_WIDTH)
        self.assertIn("_set_sticky_action_button_size(owner.sticky_mesh_auto_btn, STICKY_AUTO_MESH_BUTTON_WIDTH)", source)
        self.assertIn("tight_action_button_style(C_BTN_GREEN, owner.page_builder._action_button_font_px())", source)
        self.assertIn("_set_sticky_action_button_size(button, STICKY_ACTION_BUTTON_WIDTH)", source)
        self.assertIn('button.setProperty("_gitterburg_keep_button_size", True)', source)
        self.assertLess(block.index("_make_mesh_input"), block.index("_make_auto_mesh_button"))
        self.assertLess(block.index("_make_mesh_unit_combo"), block.index("_make_auto_mesh_button"))
        self.assertLess(block.index("_make_auto_mesh_button"), block.index("header_row.addStretch(1)"))
        self.assertGreaterEqual(STICKY_ACTIONS_SIDE_GAP, 12)
        self.assertIn("STICKY_ACTIONS_SIDE_GAP", source)

    def test_multiple_generate_all_lives_above_generate(self) -> None:
        """Multiple Generate All must stay in the shared sticky bar header."""
        source = _source("ui_components/sticky_actions_bar.py")
        state_source = _source("ui_components/main_window_mode_state_mixin.py")
        header_block = source.split("def _add_header_row", 1)[1].split("def _row_widget", 1)[0]

        self.assertEqual("A.Generate", STICKY_GENERATE_ALL_BUTTON_TEXT)
        self.assertIn("_make_generate_all_button(owner)", header_block)
        self.assertLess(header_block.index("_make_generate_all_button"), header_block.index("_make_auto_mesh_button"))
        self.assertIn("owner.sticky_generate_all_btn.clicked.connect(owner.generate_all_current_mode)", source)
        self.assertIn("def generate_all_current_mode(self) -> None:", state_source)
        self.assertIn("button.setVisible(self.current_mode == MULTIPLE_MODE)", state_source)
        self.assertIn("_sync_sticky_generate_all_button()", state_source)

    def test_multiple_page_does_not_own_generate_all_button(self) -> None:
        """Generate All must not return as a local Multiple page patch."""
        multiple_source = _source("ui_components/multiple_page.py")

        self.assertNotIn("Generate All", multiple_source)
        self.assertNotIn("sticky_generate_all_btn", multiple_source)

    def test_sticky_actions_divider_sits_above_auto_mesh_row(self) -> None:
        """A thin divider must separate mode content from the sticky action controls."""
        block = _source("ui_components/sticky_actions_bar.py")

        self.assertIn("divider.setObjectName(STICKY_DIVIDER_OBJECT_NAME)", block)
        self.assertIn("STICKY_ACTIONS_DIVIDER_HEIGHT", block)
        self.assertIn("outer.addWidget(divider)", block)
        self.assertIn("outer.setSpacing(0)", block)
        self.assertIn("outer.addSpacing(STICKY_ACTIONS_TOP_GAP)", block)
        self.assertEqual(1, STICKY_ACTIONS_DIVIDER_HEIGHT)
        self.assertEqual(8, STICKY_ACTIONS_TOP_GAP)
        self.assertEqual("StickyActionsDivider", STICKY_DIVIDER_OBJECT_NAME)
        self.assertLess(block.index("outer.addWidget(divider)"), block.index("header_widget = _row_widget()"))
        self.assertLess(block.index("outer.addWidget(divider)"), block.index("outer.addSpacing(STICKY_ACTIONS_TOP_GAP)"))
        self.assertLess(block.index("outer.addSpacing(STICKY_ACTIONS_TOP_GAP)"), block.index("owner.sticky_mesh_auto_btn"))
        self.assertLess(block.index("outer.addWidget(header_widget"), block.rindex("outer.addSpacing(STICKY_HEADER_BOTTOM_SPACING)"))
        self.assertLess(block.rindex("outer.addSpacing(STICKY_HEADER_BOTTOM_SPACING)"), block.index("actions_row = _row_widget()"))
        self.assertEqual(6, STICKY_HEADER_BOTTOM_SPACING)

    def test_sticky_action_bottom_gap_is_five_pixels(self) -> None:
        """Generate row must keep five pixels above the lower panel edge."""
        source = _source("ui_components/main_window_layout.py") + _source("ui_components/sticky_actions_bar.py")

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
        self.assertIn("tight_action_button_style(C_BTN_GREEN, self.page_builder._action_button_font_px())", block)
        self.assertNotIn("C_BTN_RED if active", block)

    def test_sticky_mesh_label_is_compact(self) -> None:
        """Sticky mesh label must stay compact beside the unit dropdown."""
        layout_source = _source("ui_components/sticky_actions_bar.py")
        language_source = Path("ui_components/main_window_language_audio_mixin.py").read_text(encoding="utf-8")

        self.assertIn("QLabel(STICKY_MESH_LABEL_TEXT)", layout_source)
        self.assertEqual("Mesh", STICKY_MESH_LABEL_TEXT)
        self.assertEqual("Mesh", STICKY_CAD_MESH_BUTTON_TEXT)
        self.assertIn('self.sticky_mesh_label.setText("Mesh")', language_source)
        self.assertIn('button.setText("Mesh")', language_source)
        self.assertNotIn('self.sticky_mesh_label = QLabel("Mesh Spacing")', layout_source)
        self.assertNotIn('sticky_mesh_label.setText(field_labels.get("Mesh Spacing"', language_source)

    def test_display_panel_owns_mesh_edges_toggle(self) -> None:
        """Display panel must own the mesh-line toggle below Color."""
        layout_source = _source("ui_components/main_window_layout.py") + _source("ui_components/sticky_actions_bar.py")
        twist_source = Path("ui_components/mode_page_variant_mixin.py").read_text(encoding="utf-8")
        color_index = layout_source.index("material_color_group_layout.addWidget(self.material_color_button")
        mesh_index = layout_source.index("material_color_group_layout.addWidget(self.display_mesh_edges_button")

        self.assertNotIn("self.sticky_mesh_edges_btn = self.page_builder._make_action_button", layout_source)
        self.assertNotIn("actions_layout.addWidget(self.sticky_mesh_edges_btn)", layout_source)
        self.assertNotIn("_make_twist_mesh_edges_button", twist_source)
        self.assertIn("self.display_mesh_edges_button = self._make_display_mesh_edges_button()", layout_source)
        self.assertIn("button.toggled.connect(self.on_surface_mesh_edges_toggled)", layout_source)
        self.assertLess(color_index, mesh_index)

    def test_display_menu_owns_mesh_line_settings(self) -> None:
        """Display menu must expose mesh-line settings without the old fixed-color path."""
        scalar_source = _source("ui_components/render_scalar_mixin.py")
        camera_source = _source("ui_components/render_camera_scene_mixin.py")
        layout_source = _source("ui_components/main_window_layout.py")
        language_source = _source("ui_components/main_window_language_audio_mixin.py")

        self.assertIn('"Display >"', layout_source)
        self.assertIn("ui.get('display_panel', 'Display')} >", language_source)
        self.assertIn("self._add_surface_mesh_edge_actions(menu)", scalar_source)
        self.assertIn("_surface_mesh_edge_color_widget", scalar_source)
        self.assertIn("SURFACE_MESH_EDGE_COLOR_SWATCHES", scalar_source)
        self.assertIn('QSlider(Qt.Orientation.Horizontal)', scalar_source)
        self.assertNotIn('QColorDialog.getColor', scalar_source)
        self.assertNotIn('menu.addMenu("Mesh Line Color")', scalar_source)
        self.assertNotIn('menu.addMenu("Mesh Line Opacity")', scalar_source)
        self.assertIn("self._surface_mesh_edge_render_color", camera_source)
        self.assertIn("prop.SetEdgeOpacity(self._surface_mesh_edge_opacity_ratio())", camera_source)
        self.assertNotIn("prop.SetEdgeColor(*pv.Color(SURFACE_MESH_EDGE_COLOR).float_rgb)", camera_source)

    def test_display_mesh_edges_toggle_is_blue_only_when_checked(self) -> None:
        """Mesh-line toggle must not keep a colored base style after it is unchecked."""
        source = _source("ui_components/main_window_layout.py")
        block = source.split("def _make_display_mesh_edges_button", 1)[1].split("def _register_surface_mesh_edge_button", 1)[0]

        self.assertIn("checked_color=C_BTN_BLUE", block)
        self.assertIn("active=False", block)
        self.assertNotIn("active=active", block)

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


def _source(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
