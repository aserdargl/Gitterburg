from __future__ import annotations

from pathlib import Path
import unittest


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

    def test_wall_layers_page_creates_required_generation_inputs(self) -> None:
        """Wall Layers mode must not regress to missing input keys."""
        source = Path("ui_components/mode_page_fields_mixin.py").read_text(encoding="utf-8")

        self.assertIn("elif mode == WALL_LAYERS_MODE", source)
        self.assertIn('"Wall Layers_dens"', source)
        self.assertIn('"Wall Layers_cell"', source)
        self.assertIn("WALL_LAYERS_TOTAL_SUFFIX", source)
        self.assertIn("WALL_LAYERS_OUTER_SUFFIX", source)
        self.assertIn("WALL_LAYERS_INNER_SUFFIX", source)
        self.assertIn("WALL_LAYERS_FILL_VOID_SUFFIX", source)
        self.assertNotIn("WALL_LAYERS_CORE_MODE_SUFFIX", source)
        self.assertNotIn("WALL_LAYERS_CORE_SUFFIX", source)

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

    def test_left_panel_extra_space_stays_below_sticky_actions(self) -> None:
        """Unused left-panel height must not appear between content and actions."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        block = source.split("def build_left_panel", 1)[1].split("def _ensure_mode_page", 1)[0]

        self.assertIn("layout.addWidget(self.stacked_widget, 0)", block)
        self.assertIn("self._build_sticky_actions_bar(layout)", block)
        self.assertIn("layout.addStretch(1)", block)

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
        self.assertIn('create_parameter_menu_group("Gradient")', gradient_source)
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
        self.assertIn("def _sync_equation_box_height", equation_source)
        self.assertIn("box.textChanged.connect", equation_source)
        self.assertNotIn("box.setMaximumHeight(120)", equation_source)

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


if __name__ == "__main__":
    unittest.main()
