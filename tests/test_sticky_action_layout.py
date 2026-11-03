from __future__ import annotations

from pathlib import Path
import unittest

from constants import (
    MESH_UNIT_COMBO_WIDTH,
    STICKY_ACTIONS_HEADER_SPACING,
    STICKY_MESH_INPUT_WIDTH,
)
from ui_components.sticky_actions_bar_constants import (
    STICKY_CAD_MESH_BUTTON_TEXT,
    STICKY_OUTPUT_BUTTON_TEXT,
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


    def test_properties_height_excludes_the_separate_tools_row(self) -> None:
        """Properties sizing must not reserve controls owned by the workbench row."""
        source = _source("ui_components/main_window_layout.py")
        block = source.split("def _sync_left_panel_stack_height", 1)[1].split("def _target_stack_height", 1)[0]
        self.assertIn("_property_stack_available_height()", block)
        self.assertNotIn('getattr(self, "sticky_actions_group", None)', block)
        self.assertNotIn('getattr(self, "sticky_mesh_auto_btn", None)', block)
        self.assertNotIn("_visible_sticky_actions_height", source)

    def test_properties_owns_its_full_column_without_legacy_spacer(self) -> None:
        """Removed Generate controls must leave no reserved slot below Properties."""
        source = _source("ui_components/main_window_layout.py")
        feature_source = _source("ui_components/feature_workbench.py")

        self.assertIn("layout.addWidget(self.stacked_widget, 1)", source)
        self.assertNotIn("left_panel_content_spacer", source + feature_source)
        self.assertNotIn("_expand_properties_spacer", feature_source)

    def test_header_does_not_restore_the_removed_solid_lattice_strip(self) -> None:
        """The removed top command strip and its construction path must stay absent."""
        root = Path(__file__).resolve().parents[1]
        main_source = _source("main_ui.py")
        source = _source("ui_components/main_window_layout.py")
        block = source.split("def build_header", 1)[1].split("def _make_header_icon_button", 1)[0]
        self.assertNotIn("solid_primitive_toolbar", main_source + block)
        for name in (
            "solid_primitive_toolbar.py",
            "solid_primitive_toolbar_constants.py",
            "lattice_command_constants.py",
            "solid_lattice_icons.py",
        ):
            self.assertFalse((root / "ui_components" / name).exists())

    def test_collapsible_titles_do_not_force_horizontal_overflow(self) -> None:
        """Long native group titles must not widen and overpaint the Properties page."""
        source = _source("ui_components/collapsible_group_box.py")
        block = source.split("def minimumSizeHint", 1)[1].split("def mousePressEvent", 1)[0]
        self.assertIn("layout.minimumSize().width()", block)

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
        from types import SimpleNamespace
        from ui_components.texture_actions_dock import preview_workspace
        calls = []
        preview_workspace(SimpleNamespace(current_mode="Normal", run_parametric_generator=calls.append))
        self.assertEqual(["Normal"], calls)
        self.assertIn("preview_workspace(owner)", connect_block)
        self.assertNotIn("preview=True", connect_block)
        self.assertLess(action_block.index("owner.sticky_preview_btn"), action_block.index("owner.sticky_generate_btn"))
        self.assertIn("_make_action_button(STICKY_PREVIEW_BUTTON_TEXT, C_BTN_BLUE)", source)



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
        self.assertEqual("STEP", STICKY_STEP_SOLID_BUTTON_TEXT)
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
        from PySide6.QtWidgets import QApplication
        from ui_components.mode_page_fields_mixin import ModePageFieldsMixin
        from types import SimpleNamespace
        app = QApplication.instance() or QApplication([])
        owner = SimpleNamespace(inputs={}, _on_mesh_unit_changed=lambda *_: None, _is_mesh_spacing_input=ModePageFieldsMixin._is_mesh_spacing_input)
        combo = ModePageFieldsMixin._mesh_unit_combo(owner, "Normal_mesh", "mm")
        self.assertEqual(MESH_UNIT_COMBO_WIDTH, combo.width())
        combo.close()
        app.processEvents()
        self.assertIn("standard_dropdown_popup_style()", global_form_source)
        self.assertIn("combo.setStyleSheet(combo.styleSheet() + standard_dropdown_popup_style())", global_form_source)
        self.assertIn("continue", global_form_source)






    def test_active_generate_button_is_removed(self) -> None:
        """The removed active-sample command must not return on either surface."""
        multiple_source = _source("ui_components/multiple_page.py") + _source("ui_components/sticky_actions_bar.py")

        self.assertNotIn("A.Generate", multiple_source)
        self.assertNotIn("sticky_generate_active_btn", multiple_source)




    def test_auto_mesh_replaces_sticky_mesh_label(self) -> None:
        """Auto Mesh must occupy the removed Mesh label position without fallback paths."""
        layout_source = _source("ui_components/sticky_actions_bar.py")
        language_source = Path("ui_components/main_window_language_audio_mixin.py").read_text(encoding="utf-8")
        theme_source = Path("ui_components/appearance_theme_mixin.py").read_text(encoding="utf-8")

        auto_position = layout_source.index("row.addWidget(owner.sticky_mesh_auto_btn)")
        input_position = layout_source.index("row.addWidget(_make_mesh_input(owner))")
        self.assertLess(auto_position, input_position)
        self.assertEqual("Mesh", STICKY_CAD_MESH_BUTTON_TEXT)
        self.assertIn('button.setText("Mesh")', language_source)
        self.assertNotIn("sticky_mesh_label", layout_source)
        self.assertNotIn("sticky_mesh_label", language_source)
        self.assertNotIn("sticky_mesh_label", theme_source)
        self.assertNotIn("STICKY_MESH_LABEL", layout_source)

    def test_display_group_owns_mesh_edges_toggle(self) -> None:
        """The same mesh toggle must remain beside Color in the Display group."""
        source = _source("ui_components/main_window_layout.py")
        self.assertIn("material_color_group_layout.addWidget(self.display_mesh_edges_button", source)
        self.assertIn("self._apply_display_group_style()", source)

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
