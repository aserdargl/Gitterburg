from __future__ import annotations


from source_behavior_fixtures import behavior_window  # noqa: F401

import unittest
from pathlib import Path

from constants import BUTTON_BORDER_RADIUS_PX, C_BTN_BLUE, C_BTN_GREEN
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
    settings_alert_button_style,
    view_tool_button_style,
)
from ui_components.texture_studio_constants import (
    TEXTURE_PREVIEW_BUTTON_TEXT,
    TEXTURE_VISUAL_PREVIEW_BUTTON_WIDTH,
)
from ui_components.navigation_constants import MAIN_MODE_TAB_RADIUS
from ui_components.navigation_styles import main_tab_action_style


ROOT = Path(__file__).resolve().parents[1]




class ButtonStyleFamiliesTest(unittest.TestCase):
    """Regression checks for centralized button style families."""

    def test_mode_page_action_buttons_use_central_family_style(self) -> None:
        from types import SimpleNamespace
        from ui_components.mode_pages import ModePageBuilder
        from ui_components.mode_page_core_mixin import ModePageCoreMixin
        from ui_components.button_styles import merge_method_button_style, coordinate_icon_button_style
        from ui_components.coordinate_system_selector import CoordinateSystemSelector
        host = SimpleNamespace(_action_button_font_px=lambda: 13, app=SimpleNamespace(merge_button_font_size=12))
        self.assertEqual(action_button_style(C_BTN_GREEN, 13), ModePageBuilder._action_button_style(host, C_BTN_GREEN))
        for active in (False, True):
            self.assertEqual(merge_method_button_style(active, 12), ModePageCoreMixin._merge_method_button_style(host, active))
        selector = CoordinateSystemSelector({}, "cartesian")
        selector.refresh_style()
        self.assertEqual(coordinate_icon_button_style(), selector.button("cartesian").styleSheet())

    def test_main_window_button_helpers_use_central_family_style(self) -> None:
        from ui_components.main_window_layout import MainWindowLayoutMixin
        self.assertEqual(header_button_style(C_BTN_BLUE, 12, 600), MainWindowLayoutMixin._header_button_style(C_BTN_BLUE, 12, 600))
        for active in (False, True):
            self.assertEqual(view_tool_button_style(active), MainWindowLayoutMixin._modern_view_button_style(active))
            self.assertEqual(display_toggle_button_style(active), MainWindowLayoutMixin._sub_tabs_display_button_style(active))

    def test_flat_commands_and_restored_tabs_keep_their_corners(self) -> None:
        from ui_components.workbench_styles import workbench_stylesheet
        # Commands stay flat; navigation returns to the original 4 px frame.
        self.assertEqual(4, BUTTON_BORDER_RADIUS_PX)
        self.assertIn(f"border-radius: {BUTTON_BORDER_RADIUS_PX}px", header_button_style(C_BTN_BLUE, 11, 400))
        self.assertEqual(4, MAIN_MODE_TAB_RADIUS)
        self.assertIn("border-radius: 4px", settings_alert_button_style())
        self.assertEqual(main_tab_action_style(alert=True), settings_alert_button_style())
        style = workbench_stylesheet()
        self.assertIn("border-radius: 4px", style)
        self.assertIn("border-radius: 7px", style)

    def test_button_factory_marks_core_button_families(self) -> None:
        from ui_components import button_factory as factory
        from ui_components.button_styles import BUTTON_FAMILY_PROPERTY, ButtonFamily
        cases = (
            (factory.make_header_button("Header", C_BTN_BLUE, 80), ButtonFamily.HEADER_ACTION),
            (factory.make_display_toggle_button("Display"), ButtonFamily.DISPLAY_TOGGLE),
            (factory.make_view_tool_button("View"), ButtonFamily.VIEW_TOOL),
            (factory.make_multiple_sample_button("Sample"), ButtonFamily.MULTIPLE_SAMPLE),
            (factory.make_multiple_variant_button("Anisotropic"), ButtonFamily.MULTIPLE_VARIANT),
        )
        for button, family in cases:
            self.assertEqual(family.value, button.property(BUTTON_FAMILY_PROPERTY))

    def test_button_layout_normalizer_uses_shared_standard(self) -> None:
        from PySide6.QtWidgets import QPushButton, QWidget
        from ui_components.main_window_form_mixin import MainWindowFormMixin
        from ui_components.button_layout import standard_button_height, standard_button_min_width
        class Host(MainWindowFormMixin, QWidget):
            def _sync_3d_button_effect(self, button):
                pass
        host = Host()
        button = QPushButton("A useful command", host)
        button.setStyleSheet("QPushButton { padding: 8px; text-align: left; }")
        host._normalize_button_layout()
        self.assertEqual(standard_button_height(button), button.height())
        self.assertGreaterEqual(button.minimumWidth(), standard_button_min_width(button))
        self.assertIn("padding: 0px", button.styleSheet())
        self.assertIn("text-align: center", button.styleSheet())

    def test_button_layout_standard_is_centralized(self) -> None:
        from PySide6.QtWidgets import QPushButton
        from constants import ACTION_BUTTON_HEIGHT
        from ui_components.button_layout import standard_button_height, standard_button_min_width
        from ui_components.button_layout_constants import STANDARD_BUTTON_HEIGHT, STANDARD_BUTTON_MIN_WIDTH, STANDARD_ACTION_BUTTON_MIN_WIDTH
        from ui_components.button_factory import make_action_button
        plain = QPushButton("OK")
        action = make_action_button("Apply", C_BTN_GREEN)
        self.assertEqual(STANDARD_BUTTON_HEIGHT, standard_button_height(plain))
        self.assertGreaterEqual(standard_button_min_width(plain), STANDARD_BUTTON_MIN_WIDTH)
        self.assertEqual(ACTION_BUTTON_HEIGHT, standard_button_height(action))
        self.assertGreaterEqual(standard_button_min_width(action), STANDARD_ACTION_BUTTON_MIN_WIDTH)

    def test_display_toggle_checked_color_override_keeps_default_path(self) -> None:
        """Display toggles should support a checked-color override."""
        default_style = display_toggle_button_style()
        custom_style = display_toggle_button_style(checked_color=C_BTN_GREEN)
        self.assertIn("QPushButton:checked { background: #6C735B", default_style)
        self.assertIn(f"QPushButton:checked {{ background: {C_BTN_GREEN}", custom_style)

    def test_display_view_axes_and_export_share_mesh_font_size(self) -> None:
        for style in (display_toggle_button_style(), view_tool_button_style(), axis_button_style(), material_color_button_style("#3A6DB5"), header_button_style(C_BTN_GREEN, DISPLAY_CONTROL_FONT_SIZE, 400)):
            self.assertIn(f"font-size: {DISPLAY_CONTROL_FONT_SIZE}", style)

    def test_region_designer_preview_controls_use_axis_family(self) -> None:
        from types import SimpleNamespace
        from PySide6.QtWidgets import QPushButton, QSlider
        from ui_components.region_designer_preview_mixin import RegionDesignerPreviewMixin
        host = SimpleNamespace(region_view_buttons={name: QPushButton(name) for name in ("Iso", "Top", "Front")}, section_cut_btn=QPushButton("Cut"), section_position_slider=QSlider(), preview_section_enabled=False, preview_section_position=25, preview_section_axis="Z", preview_section_axis_buttons={axis: QPushButton(axis) for axis in ("X", "Y", "Z")})
        for button in [*host.region_view_buttons.values(), host.section_cut_btn, *host.preview_section_axis_buttons.values()]:
            button.setCheckable(True)
        for name, selected in host.region_view_buttons.items():
            RegionDesignerPreviewMixin._sync_region_view_buttons(host, name)
            self.assertTrue(selected.isChecked())
            self.assertIn("#244F84", selected.styleSheet())
            self.assertEqual(1, sum(button.isChecked() for button in host.region_view_buttons.values()))
        for enabled in (True, False):
            host.preview_section_enabled = enabled
            RegionDesignerPreviewMixin._sync_preview_section_controls(host)
            self.assertEqual(enabled, host.section_cut_btn.isChecked())
            self.assertEqual(enabled, host.section_position_slider.isEnabled())
            self.assertEqual(25, host.section_position_slider.value())
            for axis, button in host.preview_section_axis_buttons.items():
                self.assertEqual(axis == "Z", button.isChecked())
                self.assertEqual(enabled, button.isEnabled())

    def test_settings_buttons_use_central_family_style(self) -> None:
        from ui_components.update_mixin import UpdateMixin
        from ui_components.button_styles import settings_update_button_style
        self.assertEqual(settings_alert_button_style(), UpdateMixin._settings_alert_style(None))
        self.assertEqual(settings_update_button_style(False, False), UpdateMixin._settings_update_button_style(None))

    def test_button_family_source_defines_expected_families(self) -> None:
        from ui_components.button_styles import ButtonFamily, tight_action_button_style
        for name in ("PRIMARY_ACTION", "DANGER_ACTION", "HEADER_ACTION", "DISPLAY_TOGGLE", "TEXTURE_SELECTION"):
            self.assertIsInstance(ButtonFamily[name], ButtonFamily)
        for color in (C_BTN_BLUE, C_BTN_GREEN):
            self.assertEqual(action_button_style(color, 13), tight_action_button_style(color, 13))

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
        from constants import MULTIPLE_VARIANT_BUTTON_WIDTHS
        from ui_components.button_factory import make_multiple_variant_button
        from ui_components.button_styles import BUTTON_FAMILY_PROPERTY, ButtonFamily
        self.assertEqual(94, MULTIPLE_VARIANT_BUTTON_WIDTHS["Anisotropic"])
        for label, width in MULTIPLE_VARIANT_BUTTON_WIDTHS.items():
            button = make_multiple_variant_button(label)
            self.assertEqual(width, button.width())
            self.assertEqual(ButtonFamily.MULTIPLE_VARIANT.value, button.property(BUTTON_FAMILY_PROPERTY))
            self.assertEqual(multiple_variant_button_style(False, font_px=9), button.styleSheet())

    def test_multiple_variant_context_menu_remains_the_only_global_override(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import Mock
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QPushButton
        from ui_components.multiple_page import MultiplePageMixin
        from ui_components.button_factory import make_multiple_variant_button
        button = make_multiple_variant_button("Normal")
        host = SimpleNamespace(app=SimpleNamespace(multiple_variant_buttons={"Normal": button}), _show_multiple_variant_context_menu=Mock())
        host._is_multiple_variant_button = MultiplePageMixin._is_multiple_variant_button
        host._multiple_variant_for_button = lambda widget: MultiplePageMixin._multiple_variant_for_button(host, widget)
        self.assertFalse(MultiplePageMixin._handle_ui_edit_context_menu_override(host, QPushButton(), QPoint()))
        self.assertTrue(MultiplePageMixin._handle_ui_edit_context_menu_override(host, button, QPoint()))
        self.assertEqual("Normal", host._show_multiple_variant_context_menu.call_args.args[0])

    def test_multiple_variant_context_menu_uses_shared_popup_style(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QMenu, QPushButton
        from ui_components.multiple_page import MultiplePageMixin
        from ui_components.button_styles import menu_popup_style
        captured = []
        def inspect(menu, pos):
            captured.append(menu.styleSheet())
            return None
        host = SimpleNamespace(_selected_multiple_variant=lambda: "Normal", _deactivate_multiple_variant=Mock())
        class Menu(QMenu):
            def exec(self, pos):
                return inspect(self, pos)
        with patch("ui_components.multiple_page.QMenu", Menu):
            MultiplePageMixin._show_multiple_variant_context_menu(host, "Normal", QPushButton(), QPoint())
        self.assertEqual([menu_popup_style()], captured)
        host._deactivate_multiple_variant.assert_not_called()

    def test_multiple_active_variant_button_is_blue(self) -> None:
        """Selected Multiple variant buttons must keep the blue active state."""
        self.assertIn(C_BTN_BLUE, multiple_variant_button_style(True))
        self.assertNotIn(C_BTN_GREEN, multiple_variant_button_style(True))

    def test_action_button_factory_is_single_creation_path(self) -> None:
        from unittest.mock import patch
        from ui_components.mode_page_equation_mixin import ModePageEquationMixin
        with patch("ui_components.mode_page_equation_mixin.make_action_button", return_value="button") as make:
            self.assertEqual("button", ModePageEquationMixin._make_action_button(None, "Apply", C_BTN_GREEN))
        make.assert_called_once_with("Apply", C_BTN_GREEN)

    def test_texture_buttons_use_central_selection_styles(self) -> None:
        from PySide6.QtWidgets import QPushButton
        from ui_components.texture_studio_mixin import TextureStudioPageMixin
        from types import SimpleNamespace
        from unittest.mock import Mock
        buttons = TextureStudioPageMixin._texture_selection_buttons(object())
        host = SimpleNamespace(_input_button_font_px=lambda: 11, app=SimpleNamespace(selection_controller=None))
        host._set_texture_selection = Mock()
        host._clear_texture_selection = Mock()
        TextureStudioPageMixin._connect_texture_selection(host, buttons)
        for button in buttons.values():
            self.assertIsInstance(button, QPushButton)
            button.click()
        self.assertEqual(4, host._set_texture_selection.call_count)

    def test_texture_operations_use_the_texture_selection_family(self) -> None:
        from PySide6.QtWidgets import QPushButton
        from ui_components.texture_studio_mixin import TextureStudioPageMixin
        from ui_components.button_styles import texture_selection_button_style
        buttons = {key: QPushButton(key) for key in ("relief", "roughness", "equation")}
        for button in buttons.values():
            button.setCheckable(True)
        for active in buttons:
            TextureStudioPageMixin._sync_texture_operation_buttons(__import__("types").SimpleNamespace(_input_button_font_px=lambda: 10), buttons, active)
            for key, button in buttons.items():
                self.assertEqual(key == active, button.isChecked())
                self.assertEqual(texture_selection_button_style(key == active, 13), button.styleSheet())

    def test_texture_controls_use_compact_shared_dimensions(self) -> None:
        """Texture Studio controls must keep the compact layout contract."""
        from PySide6.QtWidgets import QApplication, QSizePolicy
        from ui_components.texture_studio_mixin import TextureStudioPageMixin
        from ui_components.texture_studio_constants import TEXTURE_SELECTION_BUTTON_HEIGHT, TEXTURE_SLIDER_WIDTH
        app = QApplication.instance() or QApplication([])
        buttons = TextureStudioPageMixin._texture_selection_buttons(object())
        self.assertEqual({"brush", "surface", "object", "clear"}, set(buttons))
        self.assertEqual(156, TEXTURE_SLIDER_WIDTH)
        for button in buttons.values():
            self.assertEqual(TEXTURE_SELECTION_BUTTON_HEIGHT, button.height())
            self.assertEqual(QSizePolicy.Expanding, button.sizePolicy().horizontalPolicy())
            self.assertTrue(button.isCheckable())
            button.close()
        self.assertTrue(buttons["brush"].isChecked())
        app.processEvents()

    def test_texture_actions_match_the_shared_action_contract(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import Mock
        from PySide6.QtWidgets import QPushButton
        from ui_components.texture_actions_dock import register_texture_action_buttons, apply_workspace
        owner = SimpleNamespace(inputs={}, sticky_generate_btn=QPushButton(), sticky_output_btn=QPushButton(), current_mode="Texture Studio", apply_texture_operation=Mock(), apply_advanced_brick_pattern=Mock())
        register_texture_action_buttons(owner)
        for mode in ("Texture Studio", "Pattern"):
            self.assertIs(owner.sticky_generate_btn, owner.inputs[f"{mode}_apply_btn"])
            owner.current_mode = mode
            apply_workspace(owner)
        owner.apply_texture_operation.assert_called_once_with()
        owner.apply_advanced_brick_pattern.assert_called_once_with()
        self.assertEqual("Visual Preview", TEXTURE_PREVIEW_BUTTON_TEXT)
        self.assertGreater(TEXTURE_VISUAL_PREVIEW_BUTTON_WIDTH, 80)

    def test_texture_import_uses_the_central_stl_import_path(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import Mock
        from ui_components.texture_studio_mixin import TextureStudioPageMixin
        from ui_components.button_styles import BUTTON_FAMILY_PROPERTY, ButtonFamily
        host = SimpleNamespace(app=SimpleNamespace(import_texture_stl=Mock()), _header_button_style=Mock(return_value="color: red;"))
        button = TextureStudioPageMixin._make_texture_import_button(host)
        button.click()
        host.app.import_texture_stl.assert_called_once_with()
        self.assertEqual("Import", button.text())
        self.assertEqual(ButtonFamily.NEUTRAL_ACTION.value, button.property(BUTTON_FAMILY_PROPERTY))
        # Texture actions share the compact Texture command face.
        from ui_components.button_styles import texture_selection_button_style
        from ui_components.texture_studio_constants import TEXTURE_BUTTON_FONT_PX
        self.assertIs(True, button.property("textureCommand"))
        self.assertEqual(texture_selection_button_style(False, TEXTURE_BUTTON_FONT_PX), button.styleSheet())
        host._header_button_style.assert_not_called()



    def test_region_studio_small_buttons_use_central_styles(self) -> None:
        from types import SimpleNamespace
        from ui_components.region_studio_visual_sync_mixin import RegionStudioVisualSyncMixin
        from ui_components.region_studio_generation_mixin import RegionStudioGenerationMixin
        from ui_components.button_styles import compact_toggle_button_style, local_action_button_style
        for active in (False, True):
            self.assertEqual(compact_toggle_button_style(active), RegionStudioVisualSyncMixin._region_studio_opacity_button_style(None, active))
        host = SimpleNamespace(_action_button_font_px=lambda: 12)
        self.assertEqual(local_action_button_style(C_BTN_GREEN, "white", 12), RegionStudioGenerationMixin._region_studio_local_action_button_style(host, C_BTN_GREEN))


    def test_region_studio_menu_uses_shared_popup_style(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import patch
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QPushButton, QMenu
        from ui_components.region_studio_visual_sync_mixin import RegionStudioVisualSyncMixin
        from ui_components.button_styles import menu_popup_style
        captured = []
        def inspect(menu, pos):
            captured.append(menu.styleSheet())
            return None
        host = SimpleNamespace(_region_studio_color_icon=lambda color: QIcon())
        class Menu(QMenu):
            def exec(self, pos):
                return inspect(self, pos)
        with patch("ui_components.region_studio_visual_sync_mixin.QMenu", Menu):
            RegionStudioVisualSyncMixin._region_studio_show_color_menu(host, {"color_chip": QPushButton()})
        self.assertEqual([menu_popup_style(bg="#FFFFFF", text="#18212F", border="#D5DFEA", selected="#DEE4D6", selected_text="#0F172A", hover="#E8F0FA", item_height=20)], captured)


if __name__ == "__main__":
    unittest.main()




def test_advanced_pattern_uses_the_shared_compact_stepper(window):
    from ui_components.compact_decimal_stepper import CompactDecimalStepper
    from services.texture.surface_style_catalog import TEXTURE_PATTERN_PREFIX
    from ui_components.form_controls import FORM_CONTROL_HEIGHT, FORM_CONTROL_WIDTH
    window.switch_main_tab("texture")
    window.switch_sub_tab("Pattern")
    for name in ("brick_width", "brick_height", "joint_width", "relief_depth", "grid_angle"):
        control = window.inputs[f"{TEXTURE_PATTERN_PREFIX}_{name}"]
        assert isinstance(control, CompactDecimalStepper)
        # Steppers use the shared form-control size.
        assert (control.width(), control.height()) == (FORM_CONTROL_WIDTH, FORM_CONTROL_HEIGHT)


def test_active_texture_pages_use_the_shared_import_button(window, monkeypatch):
    from PySide6.QtWidgets import QPushButton
    from unittest.mock import Mock
    callback = Mock()
    monkeypatch.setattr(window, "import_texture_stl", callback)
    for mode in ("Texture Studio", "Pattern"):
        window.switch_main_tab("texture")
        window.switch_sub_tab(mode)
        buttons = [b for b in window.findChildren(QPushButton) if b.text() == "Import" and b.isVisible()]
        assert len(buttons) == 1, f"{mode} must expose exactly one STL import action"
        buttons[0].click()
    assert callback.call_count == 2


def test_equation_button_source_is_removed_from_standard_modes(window):
    from services.structure_equation_choice import EQUATION_STRUCTURE_ITEM
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    combo = window.inputs["Normal_type"]
    assert combo.findText(EQUATION_STRUCTURE_ITEM) >= 0
    combo.setCurrentText(EQUATION_STRUCTURE_ITEM)
    assert window.inputs["Normal_custom_eq"].isVisible()
    combo.setCurrentIndex(0)
    assert not window.inputs["Normal_custom_eq"].isVisible()
