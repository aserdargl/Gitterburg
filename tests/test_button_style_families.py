from __future__ import annotations

import ast
import unittest
from pathlib import Path

from constants import C_BTN_BLUE, C_BTN_GREEN
from ui_components.button_styles import (
    DISPLAY_CONTROL_FONT_SIZE,
    action_button_style,
    axis_button_style,
    coordinate_button_style,
    display_toggle_button_style,
    header_button_style,
    material_color_button_style,
    multiple_sample_button_style,
    multiple_tool_button_style,
    multiple_variant_button_style,
    view_tool_button_style,
)


ROOT = Path(__file__).resolve().parents[1]


def _function_source(path: Path, name: str) -> str:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            lines = source.splitlines()
            return "\n".join(lines[node.lineno - 1:node.end_lineno])
    raise AssertionError(f"{name} was not found in {path}.")


class ButtonStyleFamiliesTest(unittest.TestCase):
    """Regression checks for centralized button style families."""

    def test_mode_page_action_buttons_use_central_family_style(self) -> None:
        """Action and merge styles must delegate centrally."""
        path = ROOT / "ui_components" / "mode_pages.py"
        core_path = ROOT / "ui_components" / "mode_page_core_mixin.py"
        self.assertIn("action_button_style(", _function_source(path, "_action_button_style"))
        self.assertIn("merge_method_button_style(", _function_source(core_path, "_merge_method_button_style"))
        self.assertIn("_combo_style(", _function_source(path, "_coordinate_combo_style"))

    def test_main_window_button_helpers_use_central_family_style(self) -> None:
        """Header and viewport button styles must delegate centrally."""
        path = ROOT / "ui_components" / "main_window_layout.py"
        make_header_source = _function_source(path, "_make_header_button")
        self.assertIn("make_header_button(", make_header_source)
        self.assertIn("header_button_style(", _function_source(path, "_header_button_style"))
        self.assertIn("view_tool_button_style(", _function_source(path, "_modern_view_button_style"))
        self.assertIn("display_toggle_button_style(", _function_source(path, "_sub_tabs_display_button_style"))

    def test_button_factory_marks_core_button_families(self) -> None:
        """Central button factory must tag reusable button variants."""
        path = ROOT / "ui_components" / "button_factory.py"
        self.assertIn("ButtonFamily.HEADER_ACTION", _function_source(path, "make_header_button"))
        self.assertIn("ButtonFamily.DISPLAY_TOGGLE", _function_source(path, "make_display_toggle_button"))
        self.assertIn("ButtonFamily.VIEW_TOOL", _function_source(path, "make_view_tool_button"))
        self.assertIn("ButtonFamily.MULTIPLE_SAMPLE", _function_source(path, "make_multiple_sample_button"))
        self.assertIn("ButtonFamily.MULTIPLE_VARIANT", _function_source(path, "make_multiple_variant_button"))

    def test_button_layout_normalizer_uses_shared_standard(self) -> None:
        """Global button normalization must not restore the old 20px fallback."""
        path = ROOT / "ui_components" / "main_window_form_mixin.py"
        source = _function_source(path, "_normalize_button_layout")
        self.assertIn("standard_button_height(button)", source)
        self.assertIn("standard_button_min_width(button)", source)
        self.assertIn("_normalize_button_stylesheet(style)", source)
        self.assertNotIn("setFixedHeight(20)", source)

    def test_button_layout_standard_is_centralized(self) -> None:
        """Normal command buttons should share one height and width source."""
        source = (ROOT / "ui_components" / "button_layout.py").read_text(encoding="utf-8")
        constants_source = (ROOT / "ui_components" / "button_layout_constants.py").read_text(encoding="utf-8")
        self.assertIn("STANDARD_BUTTON_HEIGHT", constants_source)
        self.assertIn("STANDARD_BUTTON_MIN_WIDTH", constants_source)
        self.assertIn("ACTION_FAMILIES", source)

    def test_subd_button_uses_green_checked_display_style(self) -> None:
        """SubD active color must come from the shared display-toggle path."""
        source = (ROOT / "ui_components" / "main_window_layout.py").read_text(encoding="utf-8")
        style_source = (ROOT / "ui_components" / "button_styles.py").read_text(encoding="utf-8")
        self.assertIn('make_display_toggle_button("SubD", checked_color=C_BTN_GREEN)', source)
        self.assertIn("checked_color: str | None = None", style_source)
        self.assertIn("QPushButton:checked", style_source)

    def test_display_toggle_checked_color_override_keeps_default_path(self) -> None:
        """Display toggles should support SubD green without changing the default checked color."""
        default_style = display_toggle_button_style()
        subd_style = display_toggle_button_style(checked_color=C_BTN_GREEN)
        self.assertIn("QPushButton:checked { background: #6C735B", default_style)
        self.assertIn(f"QPushButton:checked {{ background: {C_BTN_GREEN}", subd_style)

    def test_display_view_axes_and_export_share_mesh_font_size(self) -> None:
        """Right-side Display, View, Axes, and Export controls must share one font source."""
        layout_source = (ROOT / "ui_components" / "main_window_layout.py").read_text(encoding="utf-8")
        for style in (
            display_toggle_button_style(),
            view_tool_button_style(),
            axis_button_style(),
            material_color_button_style("#3A6DB5"),
            header_button_style(C_BTN_GREEN, DISPLAY_CONTROL_FONT_SIZE, 400),
        ):
            self.assertIn(f"font-size: {DISPLAY_CONTROL_FONT_SIZE}", style)
        self.assertIn("display_control_group_style()", layout_source)
        self.assertIn("font_size=DISPLAY_CONTROL_FONT_SIZE", layout_source)

    def test_region_designer_preview_controls_use_axis_family(self) -> None:
        """Region designer preview camera and section controls must use axis family styles."""
        path = ROOT / "ui_components" / "region_designer_dialog.py"
        preview_path = ROOT / "ui_components" / "region_designer_preview_mixin.py"
        build_source = _function_source(path, "_build_ui")
        sync_region_source = _function_source(preview_path, "_sync_region_view_buttons")
        sync_section_source = _function_source(preview_path, "_sync_preview_section_controls")
        self.assertIn("ButtonFamily.AXIS", build_source)
        self.assertIn("axis_button_style(", build_source)
        self.assertIn("axis_button_style(", sync_region_source)
        self.assertIn("axis_button_style(", sync_section_source)
        # Regression guard: avoid reintroducing inline hard-coded preview axis styles.
        self.assertNotIn("QPushButton { background: #FFFFFF; color: #243044", build_source)
        self.assertNotIn("QPushButton:checked { background: #244F84", build_source)
        self.assertNotIn("QPushButton:checked { background: #6C735B", build_source)

    def test_settings_buttons_use_central_family_style(self) -> None:
        """Settings alert/update button styles must delegate centrally."""
        path = ROOT / "ui_components" / "update_mixin.py"
        self.assertIn("settings_alert_button_style(", _function_source(path, "_settings_alert_style"))
        self.assertIn("settings_update_button_style(", _function_source(path, "_settings_update_button_style"))

    def test_button_family_source_defines_expected_families(self) -> None:
        """The central source must expose the core semantic button families."""
        source = (ROOT / "ui_components" / "button_styles.py").read_text(encoding="utf-8")
        for family in ("PRIMARY_ACTION", "DANGER_ACTION", "HEADER_ACTION", "DISPLAY_TOGGLE", "TEXTURE_SELECTION"):
            self.assertIn(family, source)
        self.assertIn("def tight_action_button_style", source)
        self.assertIn("return action_button_style(color, font_px)", source)

    def test_shared_button_styles_have_no_padding_and_center_text(self) -> None:
        """Core shared button styles must keep labels centered with zero padding."""
        for style in (
            action_button_style(C_BTN_GREEN, 11),
            coordinate_button_style(True, 11),
            display_toggle_button_style(),
            multiple_sample_button_style(True),
            multiple_tool_button_style(C_BTN_GREEN),
            multiple_variant_button_style(False),
        ):
            self.assertIn("padding: 0px", style)
            self.assertIn("text-align: center", style)
            self.assertNotIn("padding: 0px 8px", style)
            self.assertNotIn("padding: 1px 3px", style)

    def test_multiple_buttons_use_central_factory_and_styles(self) -> None:
        """Multiple Add, Chain, and variant buttons must not restore local button patches."""
        source = (ROOT / "ui_components" / "multiple_page.py").read_text(encoding="utf-8")
        factory_source = (ROOT / "ui_components" / "button_factory.py").read_text(encoding="utf-8")
        constants_source = (ROOT / "constants.py").read_text(encoding="utf-8")
        self.assertIn("material_color_button_style(C_BTN_GREEN)", source)
        self.assertIn("_add_multiple_chain_tool", source)
        self.assertIn("make_multiple_variant_button(label)", source)
        self.assertIn("multiple_variant_button_style(active, font_px=9)", source)
        self.assertIn("MULTIPLE_VARIANT_BUTTON_WIDTHS", factory_source)
        self.assertIn('"Anisotropic": 94', constants_source)
        self.assertNotIn('QPushButton { background: #FFFFFF; color: #122033', source)

    def test_multiple_variant_context_menu_bypasses_ui_edit_menu(self) -> None:
        """Multiple variant right-click must not fall back to the UI Edit context menu."""
        multiple_source = (ROOT / "ui_components" / "multiple_page.py").read_text(encoding="utf-8")
        edit_source = _function_source(ROOT / "ui_components" / "ui_edit_inspector_mixin.py", "eventFilter")

        self.assertIn("_handle_ui_edit_context_menu_override", edit_source)
        self.assertIn('getattr(self, "page_builder", None)', edit_source)
        self.assertIn("BUTTON_FAMILY_PROPERTY", multiple_source)
        self.assertIn("ButtonFamily.MULTIPLE_VARIANT.value", multiple_source)
        self.assertLess(edit_source.index("_handle_ui_edit_context_menu_override"), edit_source.index("_show_ui_edit_context_menu"))

    def test_multiple_variant_context_menu_uses_shared_popup_style(self) -> None:
        """Multiple variant right-click menu must not fall back to the OS dark menu."""
        source = _function_source(ROOT / "ui_components" / "multiple_page.py", "_show_multiple_variant_context_menu")

        self.assertIn("menu_popup_style()", source)
        self.assertNotIn("QMenu { background:", source)

    def test_multiple_active_variant_button_is_blue(self) -> None:
        """Selected Multiple variant buttons must keep the blue active state."""
        self.assertIn(C_BTN_BLUE, multiple_variant_button_style(True))
        self.assertNotIn(C_BTN_GREEN, multiple_variant_button_style(True))

    def test_action_button_factory_is_single_creation_path(self) -> None:
        """Mode page action button creation should not duplicate factory setup."""
        path = ROOT / "ui_components" / "mode_page_equation_mixin.py"
        source = _function_source(path, "_make_action_button")
        self.assertIn("make_action_button(text, color)", source)
        self.assertNotIn("QPushButton(text)", source)
        self.assertNotIn("set_button_family", source)

    def test_texture_buttons_use_central_selection_styles(self) -> None:
        """Texture Studio selection buttons must use named central variants."""
        source = (ROOT / "ui_components" / "texture_studio_mixin.py").read_text(encoding="utf-8")
        self.assertIn("texture_selection_button_style(", source)
        self.assertIn("neutral_compact_button_style(", source)
        self.assertIn("beige_command_button_style(", source)
        self.assertNotIn("QPushButton { background: #FFFFFF; color: #3A3424", source)

    def test_texture_controls_use_compact_shared_dimensions(self) -> None:
        """Texture Studio controls must keep the compact layout contract."""
        source = (ROOT / "ui_components" / "texture_studio_mixin.py").read_text(encoding="utf-8")
        constants = (ROOT / "ui_components" / "texture_studio_constants.py").read_text(encoding="utf-8")
        self.assertIn("TEXTURE_SLIDER_WIDTH", source)
        self.assertIn("TEXTURE_SELECTION_BUTTON_WIDTH", source)
        self.assertIn("TEXTURE_SLIDER_WIDTH = 156", constants)
        self.assertIn("TEXTURE_SELECTION_BUTTON_WIDTH = 70", constants)
        self.assertIn("clear_btn.setFixedSize(TEXTURE_SELECTION_BUTTON_WIDTH, TEXTURE_SELECTION_BUTTON_HEIGHT)", source)
        self.assertIn('clear_btn.setProperty("_gitterburg_keep_button_size", True)', source)

    def test_texture_actions_match_the_shared_action_contract(self) -> None:
        """Texture Actions must not restore the duplicate subdivision button."""
        source = (ROOT / "ui_components" / "texture_studio_mixin.py").read_text(encoding="utf-8")
        self.assertIn("STICKY_ACTION_BUTTON_WIDTH, ACTION_BUTTON_HEIGHT", source)
        self.assertNotIn('"Refine"', source)
        self.assertNotIn("preview_btn.clicked.connect", source)

    def test_texture_import_uses_the_central_stl_import_path(self) -> None:
        """Texture Studio must expose a localized STL import control."""
        source = (ROOT / "ui_components" / "texture_studio_mixin.py").read_text(encoding="utf-8")
        core_source = (ROOT / "ui_components" / "mode_page_core_mixin.py").read_text(encoding="utf-8")
        geometry = (ROOT / "ui_components" / "main_window_geometry_project_mixin.py").read_text(encoding="utf-8")
        labels = (ROOT / "ui_components" / "language_update_helpers.py").read_text(encoding="utf-8")
        self.assertIn("import_texture_stl", source)
        self.assertIn("trailing_title_widgets=(import_btn,)", source)
        self.assertIn("_header_button_style(C_BTN_RED", source)
        self.assertIn("trailing_title_widgets", core_source)
        self.assertIn("def import_texture_stl", geometry)
        self.assertIn("load_imported_geometry", geometry)
        self.assertIn('"import_btn"', labels)

    def test_each_texture_sub_page_uses_the_shared_import_button(self) -> None:
        """Texture sub-pages must not duplicate or omit the STL import action."""
        source = (ROOT / "ui_components" / "texture_studio_mixin.py").read_text(encoding="utf-8")
        self.assertEqual(2, source.count("self._make_texture_import_button()"))
        self.assertIn("def _make_texture_import_button", source)

    def test_surface_finish_uses_the_shared_datawert_stepper(self) -> None:
        """Surface Finish numeric controls must keep the compact DataWert style."""
        source = (ROOT / "ui_components" / "texture_studio_mixin.py").read_text(encoding="utf-8")
        constants = (ROOT / "ui_components" / "texture_studio_constants.py").read_text(encoding="utf-8")
        self.assertIn("DataWertDecimalStepper", source)
        self.assertIn("TEXTURE_STEPPER_WIDTH = 72", constants)
        self.assertIn("TEXTURE_STEPPER_HEIGHT = 25", constants)

    def test_region_studio_small_buttons_use_central_styles(self) -> None:
        """Region Studio compact buttons must not carry local style copies."""
        visual_path = ROOT / "ui_components" / "region_studio_visual_sync_mixin.py"
        generation_path = ROOT / "ui_components" / "region_studio_generation_mixin.py"
        self.assertIn("compact_toggle_button_style(", visual_path.read_text(encoding="utf-8"))
        self.assertIn("local_action_button_style(", generation_path.read_text(encoding="utf-8"))
        self.assertNotIn("background: #F7F4E8; color: #1E2E4A", visual_path.read_text(encoding="utf-8"))

    def test_equation_toggle_fallback_uses_factory(self) -> None:
        """Equation toggle fallback should use the central button factory."""
        path = ROOT / "ui_components" / "mode_pages.py"
        source = _function_source(path, "create_mode_page")
        self.assertIn("make_equation_toggle_button(", source)
        self.assertNotIn("QPushButton(UI_LABELS[\"EN\"].get(\"equation_toggle\", \"Equation\")", source)
        self.assertNotIn("set_button_family(custom_toggle, ButtonFamily.EQUATION_TOGGLE)", source)

    def test_region_studio_menu_uses_shared_popup_style(self) -> None:
        """Color menu styling must come from the shared popup style helper."""
        path = ROOT / "ui_components" / "region_studio_visual_sync_mixin.py"
        source = _function_source(path, "_region_studio_show_color_menu")
        self.assertIn("menu_popup_style(", source)
        self.assertNotIn("QMenu { background: #FFFFFF", source)


if __name__ == "__main__":
    unittest.main()
