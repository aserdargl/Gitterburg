from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import unittest

from ui_components.main_window_language_audio_mixin import MainWindowLanguageAudioMixin
from ui_components.mode_pages import ModePageBuilder


class ModePageLayoutRulesTest(unittest.TestCase):
    """Regression checks for shared mode-page layout placement."""

    def test_lattice_sheet_selector_is_removed_from_mode_pages(self) -> None:
        """Lattice mode pages must not recreate the removed sheet selector."""
        source = Path("ui_components/mode_pages.py").read_text(encoding="utf-8")

        self.assertNotIn("_add_lattice_variant_selector", source)
        self.assertNotIn("parameters_layout.itemAt(0)", source)

    def test_lattice_sheet_selector_helpers_are_removed(self) -> None:
        """Legacy selector helpers must not restore the sheet option."""
        source = Path("ui_components/mode_page_core_mixin.py").read_text(encoding="utf-8")

        self.assertNotIn("_attach_lattice_variant_buttons_to_row", source)
        self.assertNotIn("lattice_variant", source)

    def test_mode_pages_do_not_show_horizontal_scrollbars(self) -> None:
        """Mode forms must not fall back to nested horizontal scrolling."""
        source = Path("ui_components/mode_page_core_mixin.py").read_text(encoding="utf-8")

        self.assertIn("ScrollBarAlwaysOff", source)
        self.assertIn('setObjectName("ModePageScroll")', source)
        self.assertIn("scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)", source)
        self.assertNotIn("setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)", source)

    def test_mode_page_scrollbar_uses_dedicated_style(self) -> None:
        """Mode forms need a subtle scrollbar instead of a second column track."""
        source = Path("styles.py").read_text(encoding="utf-8")

        self.assertIn("QScrollArea#ModePageScroll QScrollBar:vertical", source)
        self.assertIn("background: transparent;", source)

    def test_mode_pages_use_shared_sub_tab_header(self) -> None:
        """Every left-panel sub-tab page should start with the selected sub-tab name."""
        core_source = Path("ui_components/mode_page_core_mixin.py").read_text(encoding="utf-8")
        page_sources = "\n".join(
            Path(file_name).read_text(encoding="utf-8")
            for file_name in [
                "ui_components/advanced_pages.py",
                "ui_components/cad_sketch_page.py",
                "ui_components/custom_pages.py",
                "ui_components/fdm_printing_page.py",
                "ui_components/fusion_pages.py",
                "ui_components/mesh_workspace_page.py",
                "ui_components/mode_pages.py",
                "ui_components/multiple_page.py",
                "ui_components/plate_pages.py",
                "ui_components/porous_pages.py",
                "ui_components/texture_studio_mixin.py",
            ]
        )

        self.assertIn("def _add_mode_page_header", core_source)
        self.assertIn("QLabel(self._mode_page_title_text(mode))", core_source)
        self.assertNotIn("QLabel(self.app.mode_titles[mode])", page_sources)
        self.assertNotIn("QLabel(builder.app.mode_titles[mode])", page_sources)
        self.assertNotIn('QLabel("Multiple")', page_sources)

    def test_mode_page_title_and_negative_fonts_are_centralized(self) -> None:
        """Normal and coordinate-enabled pages must not drift in header fonts."""
        core_source = Path("ui_components/mode_page_core_mixin.py").read_text(encoding="utf-8")
        mode_source = Path("ui_components/mode_pages.py").read_text(encoding="utf-8")

        self.assertIn("MODE_PAGE_TITLE_FONT_PX", core_source)
        self.assertIn("font.setPixelSize(MODE_PAGE_TITLE_FONT_PX)", core_source)
        self.assertIn("title.setStyleSheet(MODE_PAGE_TITLE_STYLE)", core_source)
        self.assertIn("def _configure_negative_toggle", mode_source)
        self.assertIn("font.setPixelSize(NEGATIVE_TOGGLE_FONT_PX)", mode_source)
        self.assertIn("NEGATIVE_TOGGLE_COLUMN_MIN_WIDTH", mode_source)
        self.assertIn("toggle.setStyleSheet(NEGATIVE_TOGGLE_STYLE)", mode_source)
        self.assertNotIn("toggle.setFixedHeight(18)", mode_source)

    def test_mode_input_font_size_does_not_restore_large_settings_floor(self) -> None:
        """Input text and input buttons must keep the shared compact font floor."""
        theme_source = Path("ui_components/appearance_theme_mixin.py").read_text(encoding="utf-8")
        core_source = Path("ui_components/mode_page_core_mixin.py").read_text(encoding="utf-8")
        widget_source = Path("ui_components/custom_widgets.py").read_text(encoding="utf-8")
        main_source = Path("main_ui.py").read_text(encoding="utf-8")

        self.assertIn("DEFAULT_INPUT_TEXT_FONT_SIZE", theme_source)
        self.assertIn("DEFAULT_INPUT_BUTTON_FONT_SIZE", theme_source)
        self.assertIn("DEFAULT_INPUT_TEXT_FONT_SIZE", core_source)
        self.assertIn("INPUT_TEXT_FONT_SIZE_PROPERTY", main_source)
        self.assertIn("INPUT_TEXT_FONT_SIZE_PROPERTY", widget_source)
        self.assertNotIn("self.input_text_font_size = max(12", theme_source)
        self.assertNotIn("self.input_button_font_size = max(12", theme_source)
        self.assertNotIn("input_text_font_size\") or 12", widget_source)

    def test_coordinate_dropdown_is_inline_below_mode_title(self) -> None:
        """Coordinate selector should be a single dropdown below the mode title."""
        source = Path("ui_components/mode_pages.py").read_text(encoding="utf-8")
        selector = source.split("def _add_coordinate_selector", 1)[1].split("def _create_negative_toggle", 1)[0]
        core_source = Path("ui_components/mode_page_core_mixin.py").read_text(encoding="utf-8")
        header = core_source.split("def _add_mode_page_header", 1)[1].split("def _configure_mode_page_title", 1)[0]

        self.assertIn("layout.addLayout(title_row)", header)
        self.assertLess(header.index("layout.addLayout(title_row)"), header.index("self._add_coordinate_selector(layout, mode)"))
        self.assertIn("selector_row_layout = QHBoxLayout(selector_row)", selector)
        self.assertIn("selector_layout = QHBoxLayout(selector)", selector)
        self.assertIn("combo = self._create_coordinate_selector_combo(mode, active_system)", selector)
        self.assertIn("selector_layout.addWidget(combo)", selector)
        self.assertNotIn("coordinate_selector_buttons", source)
        self.assertNotIn("selector_layout = QVBoxLayout(selector)", selector)

    def test_coordinate_dropdown_aligns_with_lattice_dropdown(self) -> None:
        """Coordinate and lattice dropdown rows must share the same left edge."""
        source = Path("ui_components/mode_pages.py").read_text(encoding="utf-8")
        fields_source = Path("ui_components/mode_page_fields_mixin.py").read_text(encoding="utf-8")

        self.assertIn("NEGATIVE_TOGGLE_COLUMN_MIN_WIDTH = FORM_LABEL_MIN_WIDTH", source)
        self.assertIn("COORDINATE_SELECTOR_ROW_SPACING = FORM_ROW_SPACING", source)
        self.assertIn("label.setMinimumWidth(self._form_label_min_width_px())", fields_source)
        self.assertIn("row.setSpacing(self._form_row_spacing_px())", fields_source)

    def test_coordinate_selector_language_stays_english_when_en_active(self) -> None:
        """Coordinate selectors and mismatch notes must not restore Turkish labels in EN."""
        builder = ModePageBuilder.__new__(ModePageBuilder)
        builder.app = _CoordinateLanguageApp()
        builder._coordinate_system_for_mode = lambda _mode: "cylindrical"

        builder._refresh_coordinate_selector_texts()
        builder._update_coord_note("Gradient")

        combo = builder.app.coordinate_selector_combos["Gradient"]
        self.assertEqual(["Cartesian", "Cylindrical", "Spherical"], combo.texts)
        self.assertIn("Coordinate system (Cylindrical)", builder.app._coord_notes["Gradient"].text)
        self.assertNotIn("Koordinat", builder.app._coord_notes["Gradient"].text)

    def test_wall_layers_page_matches_normal_with_one_gap_input(self) -> None:
        """Wall Layers must expose standard TPMS controls plus only the centered Gap input."""
        source = Path("ui_components/mode_page_fields_mixin.py").read_text(encoding="utf-8")
        block = source.split("elif mode == WALL_LAYERS_MODE:", 1)[1].split('elif mode == "Hierarchic":', 1)[0]

        self.assertIn("_add_density_mode_input", block)
        self.assertIn('"Wall Layers_cell"', block)
        self.assertIn("CENTER_GAP_INPUT_SUFFIX", block)
        self.assertIn("Generated Thickness", block)

    def test_normal_modes_cannot_enable_wall_layers(self) -> None:
        """Wall-layer validation must not leak into Normal TPMS generation."""
        source = Path("ui_components/main_window_mode_state_mixin.py").read_text(encoding="utf-8")
        block = source.split("def _wall_layer_values", 1)[1].split("def _wall_layer_input_value", 1)[0]

        self.assertIn('mode == "Wall Layers"', block)
        self.assertIn("thickness_key in self.inputs", block)

    def test_mesh_spacing_rows_have_auto_toggle(self) -> None:
        """Shared mesh rows must expose Auto without local per-page patches."""
        source = Path("ui_components/mode_page_fields_mixin.py").read_text(encoding="utf-8")
        state_source = Path("ui_components/main_window_mode_state_mixin.py").read_text(encoding="utf-8")

        self.assertIn('QPushButton("Auto")', source)
        self.assertIn("C_BTN_RED if checked else C_BTN_GREEN", source)
        self.assertIn("widget.setEnabled(not checked)", source)
        self.assertIn("return self._auto_mesh_spacing_for_key(key)", state_source)
        self.assertIn("auto_mesh_spacing(*values)", state_source)

    def test_mesh_spacing_rows_put_auto_after_input(self) -> None:
        """Shared mesh rows must not regress to Auto before the input."""
        source = Path("ui_components/mode_page_fields_mixin.py").read_text(encoding="utf-8")
        block = source.split("auto_button = self._mesh_auto_button(key, unit_text)", 1)[1].split("layout.addWidget(row_widget)", 1)[0]

        self.assertLess(block.index("row.addWidget(widget)"), block.index("row.addWidget(auto_button)"))

    def test_old_send_3d_panel_is_removed_from_mode_pages(self) -> None:
        """Mode pages must not keep the old Send 3D activation panel."""
        page_files = [
            "ui_components/mode_pages.py",
            "ui_components/custom_pages.py",
            "ui_components/porous_pages.py",
            "ui_components/fusion_pages.py",
            "ui_components/plate_pages.py",
        ]
        page_source = "\n".join(Path(file_name).read_text(encoding="utf-8") for file_name in page_files)
        sticky_source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")

        self.assertFalse(Path("ui_components/fdm_printing_panel.py").exists())
        self.assertNotIn("_create_fdm_printing_group", page_source)
        self.assertNotIn("fdm_group", page_source)
        self.assertNotIn("_create_fdm_printing_group", sticky_source)
        self.assertNotIn("fdm_group", sticky_source)

    def test_old_send_3d_panel_does_not_precede_equation_blocks(self) -> None:
        """Removed Send 3D panel must not leave page-order remnants."""
        files = [
            "ui_components/mode_pages.py",
            "ui_components/porous_pages.py",
            "ui_components/fusion_pages.py",
            "ui_components/plate_pages.py",
        ]

        for file_name in files:
            source = Path(file_name).read_text(encoding="utf-8")
            self.assertNotIn("fdm_group =", source)

    def test_old_page_local_actions_are_not_built_under_sticky_bar(self) -> None:
        """Mode pages must not keep hidden local action groups above equations."""
        files = [
            "ui_components/mode_pages.py",
            "ui_components/custom_pages.py",
            "ui_components/porous_pages.py",
            "ui_components/fusion_pages.py",
            "ui_components/plate_pages.py",
        ]
        page_source = "\n".join(Path(file_name).read_text(encoding="utf-8") for file_name in files)
        layout_source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")

        self.assertNotIn("layout.addWidget(actions)", page_source)
        self.assertNotIn('"actions": actions', page_source)
        self.assertNotIn('get("actions")', layout_source)

    def test_lazy_mode_pages_refresh_stacked_geometry(self) -> None:
        """Lazy-created scroll pages must fill the available stacked panel."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        mode_state_source = Path("ui_components/main_window_mode_state_mixin.py").read_text(encoding="utf-8")

        self.assertIn("self.stacked_widget.setCurrentIndex(index)", source)
        self.assertIn("page.setGeometry(self.stacked_widget.contentsRect())", source)
        self.assertIn("self.stacked_widget.updateGeometry()", source)
        self.assertIn("LEFT_PANEL_STACK_ACTION_GAP", source)
        self.assertIn("self._sync_left_panel_stack_height()", mode_state_source)
        repaint_block = source.split("def _force_layout_repaint", 1)[1].split("def build_status_bar", 1)[0]
        self.assertIn("self._sync_left_panel_stack_height()", repaint_block)
        self.assertIn("layout.activate()", repaint_block)
        self.assertLess(
            mode_state_source.index("self._sync_sticky_mesh_control()"),
            mode_state_source.index("self._sync_left_panel_stack_height()"),
        )
        self.assertIn("self._visible_sticky_actions_height()", source)
        self.assertIn("def _target_stack_height", source)

    def test_fdm_stack_uses_available_height_for_bottom_actions(self) -> None:
        """FDM page must fill the stack so its action row can sit at the bottom."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        block = source.split("def _target_stack_height", 1)[1].split("def _visible_sticky_actions_height", 1)[0]

        self.assertIn('getattr(self, "current_mode", "") == "FDM"', block)
        self.assertIn("return available_height", block)

    def test_sticky_actions_bar_is_not_framed_as_inner_group(self) -> None:
        """Actions already lives in its own lower area and must not look double-boxed."""
        block = Path("ui_components/sticky_actions_bar.py").read_text(encoding="utf-8")

        self.assertIn("owner.sticky_actions_group = dock", block)
        self.assertNotIn('setObjectName("StickyActionsBar")', block)
        self.assertNotIn("QFrame#StickyActionsBar", block)

    def test_sticky_actions_dock_owns_divider_and_color(self) -> None:
        """Sticky actions must not fall back to the plain yellow left-panel area."""
        constants = Path("constants.py").read_text(encoding="utf-8")
        block = Path("ui_components/sticky_actions_bar.py").read_text(encoding="utf-8")

        self.assertIn('STICKY_ACTIONS_BACKGROUND = "#E8EEE6"', constants)
        self.assertIn("border-top: 1px solid", block)
        self.assertIn("STICKY_DIVIDER_OBJECT_NAME", block)
        self.assertIn("STICKY_ACTIONS_DIVIDER_HEIGHT", block)
        self.assertIn("STICKY_ACTIONS_TOP_GAP", block)
        self.assertNotIn("#C0AE7A", block)

    def test_left_panel_extra_space_pushes_sticky_actions_to_bottom(self) -> None:
        """Unused left-panel height must keep actions anchored near the lower edge."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        block = source.split("def build_left_panel", 1)[1].split("def _ensure_mode_page", 1)[0]
        sticky_block = Path("ui_components/sticky_actions_bar.py").read_text(encoding="utf-8")

        self.assertLess(block.index("left_panel_content_spacer"), block.index("build_sticky_actions_bar(self, layout)"))
        self.assertIn("QSizePolicy.Policy.Expanding", block)
        self.assertIn("STICKY_ACTIONS_BOTTOM_GAP", sticky_block)

    def test_fdm_mode_disables_left_panel_spacer(self) -> None:
        """FDM must not keep the removed FDM/FFF toggle blank space alive."""
        layout_source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        state_source = Path("ui_components/main_window_mode_state_mixin.py").read_text(encoding="utf-8")
        spacer_block = layout_source.split("def _sync_left_panel_content_spacer", 1)[1].split("def _visible_sticky_actions_height", 1)[0]
        sticky_block = state_source.split("def _sync_sticky_mesh_control", 1)[1].split("def _refresh_fdm_target_summary", 1)[0]

        self.assertIn('getattr(self, "current_mode", "") == "FDM"', spacer_block)
        self.assertIn("QSizePolicy.Policy.Fixed", spacer_block)
        self.assertIn("QSizePolicy.Policy.Expanding", spacer_block)
        self.assertIn("self._sync_left_panel_content_spacer()", sticky_block)

    def test_porous_equations_precede_live_panel(self) -> None:
        """Porous definitions must stay above the compact live panel."""
        source = Path("ui_components/porous_pages.py").read_text(encoding="utf-8")
        block = source.split("def _create_porous_page", 1)[1].split("def _porous_equation_text", 1)[0]

        self.assertLess(block.index("layout.addWidget(equation_group)"), block.index("layout.addWidget(live_group)"))

    def test_fdm_main_toggle_file_is_removed(self) -> None:
        """Removed Send 3D button must not survive as a stale helper file."""
        self.assertFalse(Path("ui_components/fdm_printing_panel.py").exists())

    def test_failed_viewport_init_clears_partial_widget_state(self) -> None:
        """Viewport init failures must not block the next initialization attempt."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")

        self.assertIn("self._clear_failed_preview_viewport()", source)
        self.assertIn("self.preview_vtk_widget = None", source)
        self.assertIn("self.plotter = None", source)

    def test_viewport_init_normalizes_missing_vedo_version(self) -> None:
        """Vedo Plotter must not fail when package metadata leaves __version__ empty."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")

        self.assertIn("self._ensure_vedo_version_string(vedo)", source)
        self.assertIn('metadata.version("vedo")', source)
        self.assertIn('vedo_module.__version__ = str(version or "0.0.0")', source)

    def test_twist_and_gradient_parameters_use_standard_collapsible_groups(self) -> None:
        """Gradient controls must use the same lined group title as Dimensions."""
        twist_source = Path("ui_components/mode_page_variant_mixin.py").read_text(encoding="utf-8")
        gradient_source = Path("ui_components/mode_page_fields_mixin.py").read_text(encoding="utf-8")
        mode_page_source = Path("ui_components/mode_pages.py").read_text(encoding="utf-8")
        helper_source = Path("ui_components/parameter_menu_group.py").read_text(encoding="utf-8")

        self.assertIn('create_parameter_menu_group("Twist", actions=self._build_twist_header_actions())', twist_source)
        self.assertIn('create_collapsible_group_box("Gradient")', gradient_source)
        self.assertNotIn("title_as_header", gradient_source)
        self.assertIn("button.setChecked(expanded)", helper_source)
        self.assertIn("button.toggled.connect(content.setVisible)", helper_source)
        self.assertIn("button.toggled.connect(lambda checked", helper_source)
        self.assertIn('button.setText(f"{title} {marker}")', helper_source)
        self.assertNotIn("_header_style", helper_source)
        self.assertIn("self.app._gradient_parameter_host = gradient_host", gradient_source)
        self.assertIn('layout.addWidget(self.app._gradient_parameter_host)', mode_page_source)
        gradient_block = gradient_source.split('elif mode == "Gradient":', 1)[1].split('elif mode == "Anisotropic":', 1)[0]
        self.assertNotIn('"Helical / Soft"', gradient_block)
        self.assertNotIn("helical_wrap", gradient_block)
        self.assertIn("gradient_layout.addLayout(helical_layout)", gradient_block)
        self.assertIn("gradient_layout.addLayout(soft_row)", gradient_block)
        self.assertIn("gradient_layout.addLayout(hdr)", gradient_block)
        self.assertIn("gradient_layout.addWidget(row_widget)", gradient_block)
        gradient_lines = {line.strip() for line in gradient_block.splitlines()}
        self.assertNotIn("layout.addWidget(gradient_host)", gradient_lines)
        self.assertNotIn("layout.addLayout(hdr)", gradient_lines)

    def test_equation_blocks_do_not_keep_fixed_blank_space(self) -> None:
        """Short equation text must not recreate the old large blank block."""
        equation_source = Path("ui_components/mode_page_equation_mixin.py").read_text(encoding="utf-8")
        constants_source = Path("constants.py").read_text(encoding="utf-8")

        self.assertIn("EQUATION_TEXT_MIN_HEIGHT", constants_source)
        self.assertIn("EQUATION_TEXT_MAX_HEIGHT", constants_source)
        self.assertIn("EQUATION_TEXT_USER_MAX_HEIGHT", constants_source)
        self.assertIn("_ResizableDragScrollPlainTextEdit", equation_source)
        self.assertIn("load_equation_box_height", equation_source)
        self.assertIn("save_equation_box_height", equation_source)
        self.assertIn("def _sync_equation_box_height", equation_source)
        self.assertIn("box.textChanged.connect", equation_source)
        self.assertNotIn("box.setMaximumHeight(120)", equation_source)

    def test_custom_equation_editors_use_shared_resizable_factory(self) -> None:
        """Editable custom equations must not keep old local fixed-height editors."""
        files = [
            "ui_components/mode_pages.py",
            "ui_components/custom_pages.py",
            "ui_components/fusion_card_builders.py",
        ]
        source = "\n".join(Path(file_name).read_text(encoding="utf-8") for file_name in files)

        self.assertEqual(source.count("create_custom_equation_editor("), 3)
        self.assertNotIn("custom_editor = QPlainTextEdit()", source)
        self.assertNotIn("equation_editor = QPlainTextEdit()", source)
        self.assertNotIn("eq_editor = QPlainTextEdit()", source)
        self.assertNotIn("setMaximumHeight(92)", source)
        self.assertNotIn("setMaximumHeight(86)", source)
        self.assertNotIn("setMaximumHeight(72)", source)

    def test_closed_live_slider_panel_stays_compact(self) -> None:
        """Closed 3D Live groups must not expand into a blank lower panel."""
        source = Path("ui_components/mode_page_core_mixin.py").read_text(encoding="utf-8")

        self.assertIn('live_group = self._make_group("3D Live")', source)
        self.assertIn("live_group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)", source)
        self.assertIn("controls_container.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)", source)
        self.assertIn("def _sync_live_group_height", source)
        self.assertIn("LIVE_SLIDER_COLLAPSED_HEIGHT", Path("constants.py").read_text(encoding="utf-8"))
        self.assertIn("live_group.setFixedHeight(LIVE_SLIDER_COLLAPSED_HEIGHT)", source)
        self.assertIn("live_group.setMaximumHeight(live_group.sizeHint().height())", source)
        self.assertIn("live_group.updateGeometry()", source)

    def test_core_layers_radius_state_does_not_require_old_lz_input(self) -> None:
        """Core Layers page creation must not revive the removed local Z input."""
        app = _RadiusStateProbe("Core Layers")

        app.update_radius_state("Core Layers")

        self.assertFalse(app.inputs["Core Layers_radius"].enabled)
        self.assertTrue(app.inputs["Core Layers_lx"].enabled)
        self.assertTrue(app.inputs["Core Layers_ly"].enabled)
        self.assertNotIn("Core Layers_lz", app.inputs)


class _RadiusStateProbe(MainWindowLanguageAudioMixin):
    def __init__(self, mode: str) -> None:
        self.current_language = "EN"
        self.imported_geometry = None
        self.coordinate_selector_combos = {}
        self.inputs = {
            f"{mode}_bound": _TextControl("Cuboid"),
            f"{mode}_radius": _StateControl(),
            f"{mode}_lx": _StateControl(),
            f"{mode}_ly": _StateControl(),
        }
        self.input_meta = {
            f"{mode}_radius": _meta(),
            f"{mode}_lx": _meta(),
            f"{mode}_ly": _meta(),
        }


class _TextControl:
    def __init__(self, text: str) -> None:
        self._text = text

    def currentText(self) -> str:
        return self._text


class _StateControl:
    def __init__(self) -> None:
        self.enabled = True

    def setEnabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)


class _RowProbe:
    def __init__(self) -> None:
        self.visible = True

    def setVisible(self, visible: bool) -> None:
        self.visible = bool(visible)


class _LabelProbe:
    def __init__(self) -> None:
        self.text = ""

    def setText(self, text: str) -> None:
        self.text = str(text)

    def setVisible(self, visible: bool) -> None:
        self.visible = bool(visible)


class _ComboProbe:
    def __init__(self) -> None:
        self.texts = []
        self.values = []
        self.index = 0

    def blockSignals(self, _blocked: bool) -> None:
        return

    def clear(self) -> None:
        self.texts.clear()
        self.values.clear()

    def addItem(self, text: str, value: str) -> None:
        self.texts.append(str(text))
        self.values.append(str(value))

    def findData(self, value: str, _role=None) -> int:
        return self.values.index(value) if value in self.values else -1

    def setCurrentIndex(self, index: int) -> None:
        self.index = int(index)


class _CoordinateLanguageApp(SimpleNamespace):
    def __init__(self) -> None:
        super().__init__(
            current_language="EN",
            coordinate_selector_combos={"Gradient": _ComboProbe()},
            _coord_notes={"Gradient": _LabelProbe()},
            inputs={"Gradient_bound": _TextControl("Cuboid")},
        )


def _meta() -> dict:
    return {"row": _RowProbe(), "label": _LabelProbe()}


if __name__ == "__main__":
    unittest.main()
