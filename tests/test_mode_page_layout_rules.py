from __future__ import annotations

from pathlib import Path
import unittest

from ui_components.main_window_language_audio_mixin import MainWindowLanguageAudioMixin


class ModePageLayoutRulesTest(unittest.TestCase):
    """Regression checks for shared mode-page layout placement."""

    def test_variant_buttons_do_not_fallback_to_first_parameter_row(self) -> None:
        """Modes without inline rows must keep form buttons out of parameter rows."""
        source = Path("ui_components/mode_pages.py").read_text(encoding="utf-8")

        self.assertIn("_attach_lattice_variant_buttons_to_row(mode, variant_target_row, selector_layout)", source)
        self.assertNotIn("parameters_layout.itemAt(0)", source)

    def test_standalone_variant_row_updates_visibility_metadata(self) -> None:
        """Standalone variant rows must be visible through the existing metadata path."""
        source = Path("ui_components/mode_page_core_mixin.py").read_text(encoding="utf-8")

        self.assertIn("_add_standalone_lattice_variant_row", source)
        self.assertIn('self.app.input_meta[f"{mode}_lattice_variant"]["row"] = row_widget', source)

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
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        block = source.split("def _build_sticky_actions_bar", 1)[1].split("def build_right_panel", 1)[0]

        self.assertIn("self.sticky_actions_group = QWidget()", block)
        self.assertNotIn('setObjectName("StickyActionsBar")', block)
        self.assertNotIn("QFrame#StickyActionsBar", block)

    def test_sticky_actions_dock_owns_divider_and_color(self) -> None:
        """Sticky actions must not fall back to the plain yellow left-panel area."""
        constants = Path("constants.py").read_text(encoding="utf-8")
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        block = source.split("def _build_sticky_actions_bar", 1)[1].split("def build_right_panel", 1)[0]

        self.assertIn('STICKY_ACTIONS_BACKGROUND = "#E8EEE6"', constants)
        self.assertIn("border-top: 1px solid", block)
        self.assertIn("StickyActionsDivider", block)
        self.assertIn("STICKY_ACTIONS_DIVIDER_HEIGHT", block)
        self.assertIn("STICKY_ACTIONS_TOP_GAP", block)
        self.assertNotIn("#C0AE7A", block)

    def test_left_panel_extra_space_pushes_sticky_actions_to_bottom(self) -> None:
        """Unused left-panel height must keep actions anchored near the lower edge."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        block = source.split("def build_left_panel", 1)[1].split("def _ensure_mode_page", 1)[0]
        sticky_block = source.split("def _build_sticky_actions_bar", 1)[1].split("def build_right_panel", 1)[0]

        self.assertLess(block.index("left_panel_content_spacer"), block.index("self._build_sticky_actions_bar(layout)"))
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

    def test_twist_and_gradient_parameters_use_collapsible_buttons(self) -> None:
        """Dense secondary parameters must stay behind compact inline buttons."""
        twist_source = Path("ui_components/mode_page_variant_mixin.py").read_text(encoding="utf-8")
        gradient_source = Path("ui_components/mode_page_fields_mixin.py").read_text(encoding="utf-8")
        mode_page_source = Path("ui_components/mode_pages.py").read_text(encoding="utf-8")
        helper_source = Path("ui_components/parameter_menu_group.py").read_text(encoding="utf-8")

        self.assertIn('create_parameter_menu_group("Twist")', twist_source)
        self.assertIn('create_parameter_menu_group("Gradient", expanded=True)', gradient_source)
        self.assertIn("button.setChecked(expanded)", helper_source)
        self.assertIn("button.toggled.connect(content.setVisible)", helper_source)
        self.assertIn("self.app._gradient_parameter_host = gradient_host", gradient_source)
        self.assertIn('layout.addWidget(self.app._gradient_parameter_host)', mode_page_source)
        gradient_block = gradient_source.split('elif mode == "Gradient":', 1)[1].split('elif mode == "Anisotropic":', 1)[0]
        self.assertIn("gradient_layout.addWidget(helical_wrap)", gradient_block)
        self.assertIn("gradient_layout.addLayout(hdr)", gradient_block)
        gradient_lines = {line.strip() for line in gradient_block.splitlines()}
        self.assertNotIn("layout.addWidget(gradient_host)", gradient_lines)
        self.assertNotIn("layout.addWidget(helical_wrap)", gradient_lines)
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
        self.assertIn("LIVE_SLIDER_COLLAPSED_HEIGHT", constants_source := Path("constants.py").read_text(encoding="utf-8"))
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
        self.coordinate_selector_buttons = {}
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


def _meta() -> dict:
    return {"row": _RowProbe(), "label": _LabelProbe()}


if __name__ == "__main__":
    unittest.main()
