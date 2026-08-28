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
    STICKY_GENERATE_ACTIVE_BUTTON_TEXT,
    STICKY_MESH_INPUT_WIDTH,
    STICKY_PREVIEW_BUTTON_WIDTH,
)
from ui_components.sticky_actions_bar_constants import (
    STICKY_CAD_MESH_BUTTON_TEXT,
    STICKY_DIVIDER_OBJECT_NAME,
    STICKY_HEADER_BOTTOM_SPACING,
    STICKY_MESH_LABEL_TEXT,
    STICKY_OUTPUT_BUTTON_TEXT,
    STICKY_REPRESENTATION_ITEMS,
    STICKY_PREVIEW_BUTTON_TEXT,
    STICKY_PREVIEW_BUTTON_TOOLTIP,
    STICKY_SURFACE_EXPORT_BUTTON_TEXT,
    STICKY_FEM_MESH_BUTTON_TEXT,
    STICKY_STEP_SOLID_BUTTON_TEXT,
)


class StickyActionLayoutTest(unittest.TestCase):
    """Regression tests for the sticky Generate/Export action row."""

    def test_status_action_row_has_no_generation_controls(self) -> None:
        """P, Generate, and Output must not return beside the status Stop action."""
        source = _source("ui_components/sticky_actions_bar.py")
        layout_source = _source("ui_components/main_window_layout.py")
        self.assertNotIn("def build_status_action_buttons", source)
        self.assertNotIn("build_status_action_buttons", layout_source)

    def test_auto_mesh_is_the_bottom_properties_control(self) -> None:
        """Auto Mesh must not return to the Feature Tree mesh header."""
        feature_source = _source("ui_components/feature_workbench.py")
        sticky_source = _source("ui_components/sticky_actions_bar.py")
        self.assertIn("self.mesh_controls_builder(self.app, layout)", feature_source)
        properties = feature_source.split("def _prepare_properties_panel", 1)[1].split("def add_feature", 1)[0]
        header = sticky_source.split("def _add_header_row", 1)[1].split("def _add_representation_row", 1)[0]
        self.assertIn("self._attach_auto_mesh_button(panel.layout())", properties)
        self.assertIn("layout.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)", properties)
        self.assertNotIn("_make_auto_mesh_button", header)

    def test_properties_height_has_no_sticky_size_hint_feedback(self) -> None:
        """Properties sizing must not oscillate with mesh-control visibility."""
        source = _source("ui_components/main_window_layout.py")
        block = source.split("def _sync_left_panel_stack_height", 1)[1].split("def _target_stack_height", 1)[0]
        self.assertNotIn("sticky_actions_group", block)
        self.assertIn("_property_stack_available_height()", block)
        self.assertNotIn("_visible_sticky_actions_height", source)

    def test_resize_refresh_does_not_force_synchronous_full_repaints(self) -> None:
        """Resize stabilization must leave painting to Qt's coalesced update cycle."""
        source = _source("ui_components/main_window_layout.py")
        block = source.split("def _apply_layout_refresh", 1)[1].split("def build_status_bar", 1)[0]
        self.assertNotIn(".repaint()", block)
        self.assertNotIn("GetRenderWindow().Render()", block)

    def test_p_preview_precedes_generate_and_uses_preview_path(self) -> None:
        """The compact blue P action must keep its direct production path."""
        source = _source("ui_components/sticky_actions_bar.py")
        connect_block = source.split("def _make_preview_button", 1)[1].split("def _make_output_button", 1)[0]
        action_block = source.split("def _action_buttons", 1)[1]

        self.assertEqual("P", STICKY_PREVIEW_BUTTON_TEXT)
        self.assertIn("mesh-free beam geometry", STICKY_PREVIEW_BUTTON_TOOLTIP)
        self.assertIn("owner.run_parametric_generator(owner.current_mode)", connect_block)
        self.assertNotIn("preview=True", connect_block)
        self.assertLess(action_block.index("owner.sticky_preview_btn"), action_block.index("owner.sticky_generate_btn"))
        self.assertIn("_make_action_button(STICKY_PREVIEW_BUTTON_TEXT, C_BTN_BLUE)", source)

    def test_preview_generate_and_output_live_below_representation(self) -> None:
        """P must sit immediately before Generate in the shared generation row."""
        source = _source("ui_components/sticky_actions_bar.py")
        builder = source.split("def build_feature_tree_mesh_controls", 1)[1].split("def set_status_action_buttons_visible", 1)[0]
        row = source.split("def _add_generation_row", 1)[1].split("def _row_widget", 1)[0]
        self.assertLess(builder.index("_add_representation_row"), builder.index("_add_generation_row"))
        self.assertIn("row.addWidget(owner.sticky_preview_btn)", row)
        self.assertIn("row.addWidget(owner.sticky_generate_btn)", row)
        self.assertIn("row.addWidget(owner.sticky_output_btn)", row)
        self.assertLess(row.index("owner.sticky_preview_btn"), row.index("owner.sticky_generate_btn"))

    def test_sticky_buttons_use_shared_width_constant(self) -> None:
        """Sticky action buttons must not return to hardcoded 90px widths."""
        source = _source("ui_components/sticky_actions_bar.py")
        self.assertIn("STICKY_ACTION_BUTTON_WIDTH", source)
        self.assertNotIn("button.setFixedSize(90, ACTION_BUTTON_HEIGHT)", source)
        self.assertGreaterEqual(ACTION_BUTTON_HEIGHT, 30)

    def test_surface_action_uses_a_short_unambiguous_label(self) -> None:
        """Sticky surface export must fit the compact action bar."""
        self.assertEqual("Surface", STICKY_SURFACE_EXPORT_BUTTON_TEXT)

    def test_export_actions_keep_surface_fem_and_step_paths_distinct(self) -> None:
        """Surface, FEM, and STEP solid exports must have separate central actions."""
        twist_source = Path("ui_components/mode_page_variant_mixin.py").read_text(encoding="utf-8")
        sticky_source = _source("ui_components/sticky_actions_bar.py")
        generation_source = Path("ui_components/main_window_generation_mixin.py").read_text(encoding="utf-8")

        menu_block = sticky_source.split("def _make_output_menu", 1)[1].split("def _parent_hidden_output_buttons", 1)[0]
        self.assertLess(menu_block.index("STICKY_SURFACE_EXPORT_BUTTON_TEXT"), menu_block.index("STICKY_FEM_MESH_BUTTON_TEXT"))
        self.assertLess(menu_block.index("STICKY_FEM_MESH_BUTTON_TEXT"), menu_block.index("STICKY_STEP_SOLID_BUTTON_TEXT"))
        self.assertEqual("Output", STICKY_OUTPUT_BUTTON_TEXT)
        self.assertEqual("FEM Mesh", STICKY_FEM_MESH_BUTTON_TEXT)
        self.assertEqual("STEP Solid", STICKY_STEP_SOLID_BUTTON_TEXT)
        self.assertIn("owner.save_current_surface_mesh", sticky_source)
        self.assertIn("owner.open_fem_mesh_dialog", sticky_source)
        self.assertIn("owner.save_current_step_solid", sticky_source)
        self.assertNotIn("Solid Export", sticky_source)
        self.assertNotIn("Solid Phase", generation_source)
        self.assertNotIn("_make_twist_mesh_edges_button", twist_source)
        self.assertNotIn("surface_mesh_edge_buttons", twist_source)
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
        global_form_source = Path("ui_components/main_window_form_mixin.py").read_text(encoding="utf-8")

        self.assertLessEqual(MESH_UNIT_COMBO_WIDTH, 32)
        self.assertIn("MESH_UNIT_COMBO_WIDTH", sticky_source)
        self.assertIn("MESH_UNIT_COMBO_WIDTH", form_source)
        self.assertIn("MESH_UNIT_COMBO_COMPACT_PROPERTY", sticky_source)
        self.assertIn("MESH_UNIT_COMBO_COMPACT_PROPERTY", form_source)
        self.assertNotIn("setFixedSize(54, 24)", sticky_source)
        self.assertNotIn("setFixedWidth(54)", form_source)
        self.assertIn("standard_dropdown_popup_style()", global_form_source)
        self.assertLess(
            global_form_source.index("standard_dropdown_popup_style()"),
            global_form_source.index("continue\n                combo.setStyleSheet(dropdown_style)"),
        )

    def test_cad_mesh_toggle_aligns_with_generate(self) -> None:
        """CAD Mesh must share Generate's size and left alignment."""
        source = Path("ui_components/cad_region_mesh_mixin.py").read_text(encoding="utf-8")
        sticky_source = _source("ui_components/sticky_actions_bar.py")
        block = source.split("def _style_sticky_cad_mesh_button", 1)[1].split("def apply_sticky_mesh_to_cad_regions", 1)[0]
        header_block = sticky_source.split("def _add_header_row", 1)[1].split("def _row_widget", 1)[0]

        self.assertEqual(STICKY_ACTION_BUTTON_WIDTH, STICKY_CAD_MESH_BUTTON_WIDTH)
        self.assertIn("button.setText(CAD_MESH_BUTTON_TEXT)", block)
        self.assertNotIn("General Mesh ON", block)
        self.assertNotIn("General Mesh OFF", block)
        self.assertLess(header_block.index("_make_cad_mesh_button"), header_block.index("_make_mesh_label"))
        self.assertIn("_set_sticky_action_button_size(owner.sticky_cad_mesh_btn, STICKY_CAD_MESH_BUTTON_WIDTH)", sticky_source)

    def test_auto_mesh_keeps_shared_button_contract(self) -> None:
        """Moved Auto Mesh must preserve the shared action-button contract."""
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
        self.assertIn(
            "_set_sticky_action_button_size(button, STICKY_ACTION_BUTTON_WIDTH)",
            source,
        )
        self.assertIn('button.setProperty("_gitterburg_keep_button_size", True)', source)
        self.assertNotIn("_make_auto_mesh_button", block)
        self.assertGreaterEqual(STICKY_ACTIONS_SIDE_GAP, 12)
        self.assertIn("STICKY_ACTIONS_SIDE_GAP", source)

    def test_mesh_representation_row_has_no_visible_label(self) -> None:
        """The shared material-volume selector must remain dropdown-only."""
        source = _source("ui_components/sticky_actions_bar.py")
        constants = _source("ui_components/sticky_actions_bar_constants.py")
        header = source.split("def _add_header_row", 1)[1].split("def _add_representation_row", 1)[0]
        representation = source.split("def _add_representation_row", 1)[1].split("def _add_generation_row", 1)[0]

        self.assertEqual(("Surface", "Tetra Volume"), tuple(item[0] for item in STICKY_REPRESENTATION_ITEMS))
        self.assertNotIn("_make_representation_combo", header)
        self.assertIn("_make_representation_combo(owner)", representation)
        self.assertIn("_make_adaptive_interior_checkbox(owner)", representation)
        self.assertNotIn("_make_representation_label", source)
        self.assertNotIn("STICKY_REPRESENTATION_LABEL_TEXT", constants)
        self.assertIn("_add_representation_row(owner, outer)", source)

    def test_multiple_active_generate_lives_above_generate(self) -> None:
        """Multiple A.Generate must stay in the shared sticky bar header."""
        source = _source("ui_components/sticky_actions_bar.py")
        state_source = _source("ui_components/main_window_mode_state_mixin.py")
        header_block = source.split("def _add_header_row", 1)[1].split("def _row_widget", 1)[0]

        self.assertEqual("A.Generate", STICKY_GENERATE_ACTIVE_BUTTON_TEXT)
        self.assertIn("_make_generate_active_button(owner)", header_block)
        self.assertIn("_make_generate_active_button(owner)", header_block)
        self.assertIn("button.clicked.connect(owner.generate_active_multiple_sample)", source)
        self.assertIn("def generate_active_multiple_sample(self) -> None:", state_source)
        self.assertIn("button.setVisible(self.current_mode == MULTIPLE_MODE)", state_source)
        self.assertIn("_sync_sticky_generate_active_button()", state_source)

    def test_multiple_page_does_not_own_active_generate_button(self) -> None:
        """A.Generate must not return as a local Multiple page patch."""
        multiple_source = _source("ui_components/multiple_page.py")

        self.assertNotIn("A.Generate", multiple_source)
        self.assertNotIn("sticky_generate_active_btn", multiple_source)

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
        self.assertNotIn("actions_row = _row_widget()", block)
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
        scalar_source = _source("ui_components/render_scalar_settings_mixin.py")
        camera_source = _source("ui_components/render_camera_scene_mixin.py")
        layout_source = _source("ui_components/main_window_layout.py")
        language_source = _source("ui_components/main_window_language_audio_mixin.py")

        self.assertIn('"Display >"', layout_source)
        self.assertIn("ui.get('display_panel', 'Display')} >", language_source)
        self.assertIn("self._add_surface_mesh_edge_actions(menu)", scalar_source)
        self.assertIn("_surface_mesh_edge_color_widget", scalar_source)
        self.assertIn("SURFACE_MESH_EDGE_COLOR_SWATCHES", scalar_source)
        self.assertIn('_NoScrollSlider(Qt.Orientation.Horizontal)', scalar_source)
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

    def test_status_stop_button_follows_sound_button(self) -> None:
        """The separate Stop control must stay immediately right of the sound control."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        status_button = source.index("layout.addWidget(self.status_message_button)")
        sound_button = source.index("layout.addWidget(self.sound_button)")
        stop_button = source.index("layout.addWidget(self.status_stop_button)")
        self.assertLess(status_button, sound_button)
        self.assertLess(sound_button, stop_button)
        self.assertIn("self.status_notifications.history_text()", source)
        self.assertIn("self.status_notifications.mark_read()", source)


def _source(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
