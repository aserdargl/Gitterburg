from __future__ import annotations

from source_behavior_fixtures import select_mode

from pathlib import Path
from types import SimpleNamespace
import unittest

from ui_components.main_window_language_audio_mixin import MainWindowLanguageAudioMixin
from ui_components.main_window_layout import MainWindowLayoutMixin
from ui_components.mode_pages import ModePageBuilder


import pytest
from source_behavior_fixtures import behavior_window  # noqa: F401


@pytest.mark.parametrize(
    ("family", "mode", "structure_input", "sample_input"),
    [
        ("lattice", "Normal", "Normal_type", "Normal_lx"),
        ("lattice", "Gradient", "Gradient_type", "Gradient_lx"),
        ("lattice", "Hybrid", "hy_cell", "Hybrid_lx"),
        ("tpms", "Normal", "Normal_type", "Normal_lx"),
        ("tpms", "Custom Field", "cf_cell", "Custom Field_lx"),
        ("tpms", "Gyroid-Diamond Morphing", "morph_material_1", "Gyroid-Diamond Morphing_lx"),
        ("porous", "Stochastic Foam", "Stochastic Foam_cell", "Stochastic Foam_lx"),
        ("multiple", "Multiple", "Multiple_structure", "Multiple_lx"),
        ("advanced", "Equation", "Equation_type", "Equation_lx"),
        ("advanced", "Weierstrass Parametric", "Weierstrass Parametric_surface", "Weierstrass Parametric_lx"),
    ],
)
def test_model_inspector_starts_with_structure_and_sample(
    window, family, mode, structure_input, sample_input,
):
    from PySide6.QtWidgets import QApplication

    select_mode(window, family, mode)
    QApplication.processEvents()
    structure, sample, *_ = window._grouped_inspectors[mode].panels
    for section, key, title in (
        (structure, structure_input, "Structure"),
        (sample, sample_input, "Sample and Boundary"),
    ):
        assert section.parentWidget().isAncestorOf(window.inputs[key])
        heading = section.itemAt(0).widget()
        if hasattr(heading, "title"):
            assert heading.accessibleName() == title
        else:
            assert heading.text() == title
    assert structure.parentWidget().y() < sample.parentWidget().y()


@pytest.mark.parametrize("mode", ["Fusion", "Nested"])
def test_fusion_placement_stays_above_region_cards(window, mode):
    select_mode(window, "fusion", mode)
    structure, sample, details = window._grouped_inspectors[mode].panels
    assert structure.parentWidget().isAncestorOf(window.sequential_pages[mode].count_input)
    assert sample.parentWidget().isAncestorOf(window.inputs[f"{mode}_z_origin"])
    assert details.parentWidget().isAncestorOf(window.sequential_pages[mode].container)


def _item_after_header_stretch(header):
    """Return the first widget after the header stretch (Live comes before Negative)."""
    stretches = [i for i in range(header.count()) if header.itemAt(i).spacerItem() is not None]
    assert len(stretches) == 1, stretches
    return header.itemAt(stretches[0] + 1).widget()


class ModePageLayoutRulesTest(unittest.TestCase):
    """Regression checks for shared mode-page layout placement."""

    @pytest.fixture(autouse=True)
    def _behavior_host(self, window):
        self.window = window

    def page(self, family="lattice", mode="Normal"):
        from PySide6.QtWidgets import QApplication

        select_mode(self.window, family, mode)
        QApplication.processEvents()
        return self.window.stacked_widget.currentWidget()

    def test_lattice_form_selector_is_shared_by_mode_pages(self):
        from services.lattice_variant_constants import (
            LATTICE_VARIANT_KEY,
            LATTICE_VARIANTS,
        )

        for mode in ("Normal", "Gradient", "Shift"):
            self.page(mode=mode)
            combo = self.window.inputs[f"{mode}_{LATTICE_VARIANT_KEY}"]
            self.assertEqual(
                list(LATTICE_VARIANTS),
                [combo.itemText(i) for i in range(combo.count())],
            )

    def test_lattice_form_visibility_uses_the_family_source(self):
        from services.lattice_variant_constants import LATTICE_VARIANT_KEY

        for family, visible in (("lattice", True), ("tpms", False)):
            self.page(family)
            row = self.window.input_meta[f"Normal_{LATTICE_VARIANT_KEY}"]["row"]
            self.assertEqual(visible, not row.isHidden())

    def test_node_junction_control_is_owned_by_the_cell_section(self):
        from services.node_sphere_constants import (
            NODE_SPHERE_DIAMETER_KEY,
            NODE_JUNCTION_SHAPES,
        )

        self.page()
        w = self.window
        row = w.input_meta[f"Normal_{NODE_SPHERE_DIAMETER_KEY}"]["row"]
        sample = w.page_meta["Normal"]["section_titles"]["sample"]
        self.assertTrue(w._grouped_inspectors["Normal"].host.isAncestorOf(row))
        self.assertFalse(sample.isAncestorOf(row))
        combo = w.inputs["Normal_node_junction_shape"]
        self.assertEqual(
            list(NODE_JUNCTION_SHAPES),
            [combo.itemText(i) for i in range(combo.count())],
        )

    def test_mode_pages_do_not_show_horizontal_scrollbars(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QSizePolicy

        for family, mode in (
            ("lattice", "Normal"),
            ("fusion", "Fusion"),
            ("fdm", "FDM"),
        ):
            page = self.page(family, mode)
            self.assertEqual(
                Qt.ScrollBarPolicy.ScrollBarAlwaysOff, page.horizontalScrollBarPolicy()
            )
            self.assertEqual("ModePageScroll", page.objectName())
            self.assertEqual(
                QSizePolicy.Policy.Expanding, page.sizePolicy().verticalPolicy()
            )

    def test_mode_page_scrollbar_uses_dedicated_style(self):
        from styles import get_global_stylesheet
        from test_input_padding import declarations

        values = declarations(
            get_global_stylesheet(), "QScrollArea#ModePageScroll QScrollBar:vertical"
        )
        self.assertEqual("transparent", values["background"].strip())

    def test_tpms_morphology_is_never_shown_as_a_separate_window(self):
        from PySide6.QtCore import QEvent, QObject
        from PySide6.QtWidgets import QApplication
        from ui_components.tpms_morphology_selector import TpmsMorphologySelector

        standalone_shows = []

        class ShowObserver(QObject):
            def eventFilter(self, widget, event):
                if (event.type() == QEvent.Type.Show
                        and isinstance(widget, TpmsMorphologySelector) and widget.isWindow()):
                    standalone_shows.append(widget)
                return False

        observer = ShowObserver()
        app = QApplication.instance()
        app.installEventFilter(observer)
        try:
            page = self.page("tpms", "Custom Field")
            selector = self.window.tpms_morphology_selectors["Custom Field"]
            self.assertTrue(page.isAncestorOf(selector))
            self.assertEqual([], standalone_shows)
        finally:
            app.removeEventFilter(observer)

    def test_mode_pages_use_shared_sub_tab_header(self):
        from PySide6.QtWidgets import QLabel

        w = self.window
        for family, mode in (
            ("lattice", "Normal"),
            ("lattice", "Advanced"),
            ("fusion", "Fusion"),
            ("fdm", "FDM"),
            ("porous", "Stochastic Foam"),
            ("texture", "Texture Studio"),
        ):
            page = self.page(family, mode)
            title = w.page_meta[mode]["title"]
            self.assertIsInstance(title, QLabel)
            self.assertEqual(w.mode_titles.get(mode, mode), title.text())
            self.assertTrue(page.isAncestorOf(title))

    def test_mode_page_title_and_negative_fonts_are_centralized(self):
        from ui_components.mode_page_core_mixin import MODE_PAGE_TITLE_FONT_PX

        for mode in ("Normal", "Gradient"):
            self.page(mode=mode)
            title = self.window.page_meta[mode]["title"]
            title.ensurePolished()
            self.assertEqual(MODE_PAGE_TITLE_FONT_PX, title.font().pixelSize())
            self.assertIn("color: #0F172A", title.styleSheet())
            self.assertTrue(title.font().bold())
            toggle = self.window.negative_generation_buttons[mode]
            toggle.ensurePolished()
            self.assertTrue(toggle.isCheckable())
            self.assertEqual("Negative", toggle.text())
            self.assertTrue(toggle.icon().isNull())
            self.assertGreaterEqual(toggle.width(), toggle.fontMetrics().horizontalAdvance(toggle.text()))
            self.assertEqual(
                self.window.coordinate_system_selectors[mode].button("cartesian").height(),
                toggle.height(),
            )

    def test_mode_input_font_size_does_not_restore_large_settings_floor(self):
        from ui_components.main_window_state_constants import (
            DEFAULT_INPUT_TEXT_FONT_SIZE,
            DEFAULT_INPUT_BUTTON_FONT_SIZE,
        )
        from PySide6.QtWidgets import QApplication
        from ui_components.main_window_startup_constants import (
            INPUT_TEXT_FONT_SIZE_PROPERTY,
            INPUT_BUTTON_FONT_SIZE_PROPERTY,
        )

        w = self.window
        w._on_input_text_font_size_changed(1)
        w._on_input_button_font_size_changed(1)
        self.assertEqual(DEFAULT_INPUT_TEXT_FONT_SIZE, w.input_text_font_size)
        self.assertEqual(DEFAULT_INPUT_BUTTON_FONT_SIZE, w.input_button_font_size)
        self.assertEqual(
            DEFAULT_INPUT_TEXT_FONT_SIZE, w.page_builder._input_text_font_px()
        )
        self.assertEqual(
            DEFAULT_INPUT_TEXT_FONT_SIZE,
            QApplication.instance().property(INPUT_TEXT_FONT_SIZE_PROPERTY),
        )
        self.assertEqual(
            DEFAULT_INPUT_BUTTON_FONT_SIZE,
            QApplication.instance().property(INPUT_BUTTON_FONT_SIZE_PROPERTY),
        )

    def test_structure_selector_uses_family_specific_label(self):
        from constants import TRUSS_LATTICE_LABEL, LATTICE_LABEL

        for family, label in (
            ("lattice", TRUSS_LATTICE_LABEL),
            ("tpms", LATTICE_LABEL),
        ):
            self.page(family)
            self.assertEqual(
                label, self.window.input_meta["Normal_type"]["label"].text()
            )

    def test_unit_cell_geometry_is_removed_outside_truss_lattice(self):
        from ui_components.unit_cell_geometry_controls import (
            unit_cell_metric_input_keys,
        )

        self.page("lattice")
        w = self.window
        original_group = w.page_meta["Normal"]["unit_cell_geometry"]["group"]
        self.assertIsNotNone(original_group)
        self.page("tpms")
        self.assertIsNone(w.page_meta["Normal"]["unit_cell_geometry"]["group"])
        for key in unit_cell_metric_input_keys("Normal"):
            self.assertNotIn(key, w.inputs)
        self.page("lattice")
        self.assertIs(original_group, w.page_meta["Normal"]["unit_cell_geometry"]["group"])

    def test_coordinate_icons_are_inline_beside_mode_title(self):
        from ui_components.coordinate_system_selector import CoordinateSystemSelector
        from source_behavior_fixtures import containing_layout

        page = self.page()
        w = self.window
        selector = w.coordinate_system_selectors["Normal"]
        self.assertIsInstance(selector, CoordinateSystemSelector)
        layout = page.widget().layout()
        title_row = w.page_builder._mode_header_layouts["Normal"]
        # The icons sit in the header row directly after the mode title.
        self.assertIs(title_row, containing_layout(layout, selector))
        self.assertEqual(
            w.page_builder._mode_page_title_text("Normal"),
            title_row.itemAt(0).widget().text(),
        )
        self.assertEqual(1, title_row.indexOf(selector))

    def test_coordinate_buttons_share_row_with_spaced_mode_toggles(self):
        from source_behavior_fixtures import containing_layout
        from PySide6.QtCore import QPoint

        self.page()
        w = self.window
        selector = w.coordinate_system_selectors["Normal"]
        combo = w.inputs["Normal_type"]
        live = w.page_meta["Normal"]["live_toggle"]
        negative = w.negative_generation_buttons["Normal"]
        header = w.page_builder._mode_header_layouts["Normal"]
        self.assertGreater(header.indexOf(live), 0)
        self.assertGreater(header.indexOf(negative), header.indexOf(live))
        self.assertEqual(live.mapTo(w, QPoint()).y(), negative.mapTo(w, QPoint()).y())
        # Coordinate icons share the header row, left of the spaced toggles.
        self.assertGreater(header.indexOf(selector), 0)
        self.assertLess(header.indexOf(selector), header.indexOf(live))
        self.assertLess(
            selector.mapTo(w, QPoint(selector.width(), 0)).x(), live.mapTo(w, QPoint()).x()
        )
        self.assertEqual(
            selector.mapTo(w, selector.rect().center()).y(),
            negative.mapTo(w, negative.rect().center()).y(),
        )
        row = containing_layout(w.input_meta["Normal_type"]["row"].layout(), combo)
        self.assertEqual(w.page_builder._form_row_spacing_px(), row.spacing())
        self.assertGreaterEqual(
            w.input_meta["Normal_type"]["label"].minimumWidth(),
            w.page_builder._form_label_min_width_px(),
        )

    def test_coordinate_selector_language_stays_english_when_en_active(self) -> None:
        """Coordinate selectors and mismatch notes must not restore Turkish labels in EN."""
        builder = ModePageBuilder.__new__(ModePageBuilder)
        builder.app = _CoordinateLanguageApp()
        builder._coordinate_system_for_mode = lambda _mode: "cylindrical"

        builder._refresh_coordinate_selector_texts()
        builder._update_coord_note("Gradient")

        selector = builder.app.coordinate_system_selectors["Gradient"]
        self.assertEqual("Cylindrical", selector.labels["cylindrical"])
        self.assertIn(
            "Coordinate system (Cylindrical)", builder.app._coord_notes["Gradient"].text
        )
        self.assertNotIn("Koordinat", builder.app._coord_notes["Gradient"].text)

    def test_wall_layers_page_matches_normal_with_one_gap_input(self):
        from services.model_service_constants import CENTER_GAP_INPUT_SUFFIX

        self.page("tpms", "Wall Layers")
        w = self.window
        for key in (
            "Wall Layers_dens",
            "Wall Layers_cell",
            f"Wall Layers{CENTER_GAP_INPUT_SUFFIX}",
        ):
            self.assertIn(key, w.inputs)
        self.assertEqual(
            "Gap", w.input_meta[f"Wall Layers{CENTER_GAP_INPUT_SUFFIX}"]["label"].text()
        )
        self.assertIn("Wall Layers_field_thickness", w.inputs)

    def test_normal_modes_cannot_enable_wall_layers(self):
        from ui_components.main_window_mode_state_mixin import MainWindowModeStateMixin
        from services.model_service_constants import WALL_LAYERS_THICKNESS_SUFFIX
        from unittest.mock import Mock

        host = MainWindowModeStateMixin()
        host.inputs = {
            f"{mode}{WALL_LAYERS_THICKNESS_SUFFIX}": object()
            for mode in ("Normal", "Wall Layers")
        }
        host.get_val = Mock(return_value=1)
        self.assertFalse(host._wall_layer_values("Normal")["wall_layers_enabled"])
        self.assertTrue(host._wall_layer_values("Wall Layers")["wall_layers_enabled"])
        host.inputs.clear()
        self.assertFalse(host._wall_layer_values("Wall Layers")["wall_layers_enabled"])

    def test_mesh_spacing_rows_have_auto_toggle(self):
        from unittest.mock import patch
        from constants import C_BTN_RED, C_BTN_GREEN

        self.page()
        w = self.window
        field = w.inputs["Normal_mesh"]
        button = w.input_meta["Normal_mesh"]["auto"]
        self.assertEqual("Auto", button.text())
        button.setChecked(False)
        self.assertTrue(field.isEnabled())
        self.assertIn(C_BTN_GREEN, button.styleSheet())
        with patch.object(w, "_auto_mesh_spacing_for_key", return_value=0.123):
            button.setChecked(True)
            self.assertFalse(field.isEnabled())
            self.assertAlmostEqual(0.123, w.get_val("Normal_mesh"))
        self.assertIn(C_BTN_RED, button.styleSheet())
        button.setChecked(False)

    def test_mesh_spacing_rows_put_auto_after_input(self):
        from source_behavior_fixtures import containing_layout

        self.page()
        w = self.window
        meta = w.input_meta["Normal_mesh"]
        row = containing_layout(meta["row"].layout(), w.inputs["Normal_mesh"])
        self.assertGreater(
            row.indexOf(meta["auto"]), row.indexOf(w.inputs["Normal_mesh"])
        )

    def test_old_send_3d_panel_is_removed_from_mode_pages(self):
        self.assertFalse(Path("ui_components/fdm_printing_panel.py").exists())
        from PySide6.QtWidgets import QPushButton

        w = self.window
        for family, mode in (
            ("lattice", "Normal"),
            ("fusion", "Fusion"),
            ("porous", "Stochastic Foam"),
        ):
            page = self.page(family, mode)
            self.assertNotIn(
                "Send 3D", [b.text() for b in page.findChildren(QPushButton)]
            )
        self.assertFalse(hasattr(w.page_builder, "_create_fdm_printing_group"))

    def test_old_send_3d_panel_does_not_precede_equation_blocks(self):
        from PySide6.QtWidgets import QGroupBox

        for family, mode in (
            ("lattice", "Normal"),
            ("fusion", "Fusion"),
            ("porous", "Stochastic Foam"),
        ):
            page = self.page(family, mode)
            self.assertFalse(
                any(
                    "Send 3D" in group.title() for group in page.findChildren(QGroupBox)
                )
            )
            self.assertTrue(
                page.isAncestorOf(self.window.page_meta[mode]["equation_box"])
            )

    def test_old_page_local_actions_are_not_built_under_sticky_bar(self):
        from PySide6.QtWidgets import QPushButton

        for family, mode in (
            ("lattice", "Normal"),
            ("fusion", "Fusion"),
            ("porous", "Stochastic Foam"),
        ):
            page = self.page(family, mode)
            self.assertNotIn("actions", self.window.page_meta[mode])
            self.assertFalse(
                any(
                    b.text() in ("Generate", "Preview")
                    for b in page.findChildren(QPushButton)
                )
            )

    def test_lazy_mode_pages_refresh_stacked_geometry(self):
        from PySide6.QtWidgets import QApplication

        w = self.window
        for mode in ("Shift", "Gradient", "Normal"):
            page = self.page(mode=mode)
            QApplication.processEvents()
            self.assertEqual(w.stacked_widget.contentsRect(), page.geometry())
            self.assertEqual(w.stacked_widget.currentWidget(), page)
            self.assertGreater(w.stacked_widget.height(), 100)

    def test_every_properties_stack_uses_all_available_height(self) -> None:
        """Every mode must give the full Properties column to its page stack."""
        layout = object.__new__(MainWindowLayoutMixin)

        for mode in ("FDM", "Fusion", "Nested", "Normal"):
            layout.current_mode = mode
            self.assertEqual(500, layout._target_stack_height(420, 500))

    def test_properties_column_has_no_legacy_generate_spacer(self):
        from source_behavior_fixtures import containing_layout

        self.page()
        w = self.window
        layout = containing_layout(
            w.stacked_widget.parentWidget().layout(), w.stacked_widget
        )
        self.assertIsNotNone(layout)
        self.assertGreater(layout.stretch(layout.indexOf(w.stacked_widget)), 0)
        self.assertFalse(hasattr(w, "left_panel_content_spacer"))
        self.assertFalse(hasattr(w, "_sync_left_panel_content_spacer"))

    def test_porous_page_does_not_restore_bottom_live_panel(self):
        from PySide6.QtWidgets import QGroupBox

        page = self.page("porous", "Stochastic Foam")
        meta = self.window.page_meta["Stochastic Foam"]
        self.assertTrue(page.isAncestorOf(meta["equation_box"]))
        self.assertIsNotNone(meta["live_toggle"])
        self.assertFalse(
            any(g.title().endswith("3D Live") for g in page.findChildren(QGroupBox))
        )

    def test_fdm_main_toggle_file_is_removed(self) -> None:
        """Removed Send 3D button must not survive as a stale helper file."""
        self.assertFalse(Path("ui_components/fdm_printing_panel.py").exists())

    def test_failed_viewport_init_clears_partial_widget_state(self):
        from PySide6.QtWidgets import QWidget, QVBoxLayout
        from PySide6.QtCore import QCoreApplication, QEvent
        from shiboken6 import isValid

        host = MainWindowLayoutMixin()
        parent = QWidget()
        host.preview_layout = QVBoxLayout(parent)
        widget = QWidget()
        host.preview_vtk_widget = widget
        host.preview_layout.addWidget(widget)
        host.plotter = object()
        host._clear_failed_preview_viewport()
        self.assertIsNone(host.preview_vtk_widget)
        self.assertIsNone(host.plotter)
        self.assertIsNone(host.preview_interactor)
        self.assertEqual(0, host.preview_layout.count())
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertFalse(isValid(widget))
        parent.close()
        parent.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_viewport_init_normalizes_missing_vedo_version(self):
        from unittest.mock import patch
        from importlib.metadata import PackageNotFoundError

        for initial in (None, "", 123):
            module = SimpleNamespace(__version__=initial)
            with patch(
                "ui_components.main_window_layout.metadata.version",
                return_value="2026.1",
            ):
                MainWindowLayoutMixin._ensure_vedo_version_string(module)
            self.assertEqual("2026.1", module.__version__)
        module = SimpleNamespace()
        with patch(
            "ui_components.main_window_layout.metadata.version",
            side_effect=PackageNotFoundError,
        ):
            MainWindowLayoutMixin._ensure_vedo_version_string(module)
        self.assertEqual("0.0.0", module.__version__)

    def test_twist_and_gradient_parameters_use_standard_collapsible_groups(self):
        from ui_components.collapsible_group_box import CollapsibleGroupBox
        from ui_components.parameter_menu_group import create_parameter_menu_group

        self.page(mode="Gradient")
        w = self.window
        group = w._gradient_parameter_host
        self.assertIsInstance(group, CollapsibleGroupBox)
        self.assertTrue(group.isAncestorOf(w.inputs["g_helical_turns"]))
        self.assertTrue(group.isAncestorOf(w.inputs["g_helical_softness"]))
        self.assertTrue(w.stacked_widget.currentWidget().isAncestorOf(group))
        for control in w.twist_controls["Gradient"].values():
            if hasattr(control, "parentWidget"):
                self.assertTrue(control.parentWidget())
        host, layout, button = create_parameter_menu_group("Parameters")
        content = layout.parentWidget()
        button.setChecked(True)
        self.assertFalse(content.isHidden())
        self.assertIn("Parameters", button.text())
        button.setChecked(False)
        self.assertTrue(content.isHidden())
        host.close()
        host.deleteLater()
        from PySide6.QtCore import QCoreApplication, QEvent

        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_equation_blocks_do_not_keep_fixed_blank_space(self):
        from constants import (
            EQUATION_TEXT_MIN_HEIGHT,
            EQUATION_TEXT_MAX_HEIGHT,
            EQUATION_TEXT_USER_MAX_HEIGHT,
        )
        from ui_components.custom_widgets import _ResizableDragScrollPlainTextEdit
        from unittest.mock import patch

        self.page()
        w = self.window
        with (
            patch(
                "ui_components.mode_page_equation_mixin.load_equation_box_height",
                return_value=None,
            ),
            patch(
                "ui_components.mode_page_equation_mixin.save_equation_box_height"
            ) as save,
        ):
            group, box = w.page_builder._create_equation_group()
            self.assertIsInstance(box, _ResizableDragScrollPlainTextEdit)
            box.setPlainText("one line")
            self.assertLessEqual(box.height(), EQUATION_TEXT_MAX_HEIGHT)
            short = box.height()
            box.setPlainText("line\n" * 50)
            self.assertGreater(box.height(), short)
            box.set_user_height(min(210, EQUATION_TEXT_USER_MAX_HEIGHT))
            box.userHeightChanged.emit(min(210, EQUATION_TEXT_USER_MAX_HEIGHT))
            save.assert_called_once_with(min(210, EQUATION_TEXT_USER_MAX_HEIGHT))
            box.setPlainText("short again")
            self.assertEqual(min(210, EQUATION_TEXT_USER_MAX_HEIGHT), box.height())
            self.assertGreaterEqual(box.height(), EQUATION_TEXT_MIN_HEIGHT)
        group.close()
        group.deleteLater()
        from PySide6.QtCore import QCoreApplication, QEvent

        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_custom_equation_editors_use_shared_resizable_factory(self):
        from ui_components.custom_widgets import _ResizableDragScrollPlainTextEdit
        from constants import EQUATION_TEXT_USER_MAX_HEIGHT

        self.page()
        editors = [self.window.inputs["Normal_custom_eq"]]
        self.page("fusion", "Fusion")
        editors.append(self.window.sequential_pages["Fusion"].structures[0]["eq"])
        self.page("tpms", "Custom Field")
        editors.append(self.window.inputs["Custom Field_custom_eq"])
        for editor in editors:
            self.assertIsInstance(editor, _ResizableDragScrollPlainTextEdit)
            self.assertEqual(EQUATION_TEXT_USER_MAX_HEIGHT, editor.maximumHeight())

    def test_live_slider_uses_header_toggle_without_old_bottom_panel(self):
        from unittest.mock import patch

        self.page()
        w = self.window
        toggle = w.page_meta["Normal"]["live_toggle"]
        self.assertIs(
            toggle, _item_after_header_stretch(w.page_builder._mode_header_layouts["Normal"])
        )
        with patch.object(
            w.inline_live_slider_controller, "set_mode_enabled"
        ) as enabled:
            toggle.setChecked(True)
            enabled.assert_called_with("Normal", True)
            toggle.setChecked(False)
            enabled.assert_called_with("Normal", False)

    def test_old_fusion_live_slider_group_cannot_return(self):
        from PySide6.QtWidgets import QGroupBox
        from unittest.mock import patch
        from ui_components.fusion_pages import bind_sequential_inline_sliders

        page = self.page("fusion", "Fusion")
        w = self.window
        self.assertFalse(
            any("Fusion Sliders" in g.title() for g in page.findChildren(QGroupBox))
        )
        with patch.object(w.inline_live_slider_controller, "bind") as bind:
            bind_sequential_inline_sliders(
                w.page_builder, "Fusion", w.page_meta["Fusion"]["live_toggle"]
            )
            self.assertGreaterEqual(bind.call_count, len(w.sequential_pages["Fusion"].structures) * 2)

    def test_standard_modes_all_receive_header_live_controls(self):
        for mode in ("Normal", "Gradient", "Shift", "Anisotropic", "Hierarchic"):
            self.page(mode=mode)
            toggle = self.window.page_meta[mode]["live_toggle"]
            self.assertIs(
                toggle,
                _item_after_header_stretch(self.window.page_builder._mode_header_layouts[mode]),
            )
            self.assertIs(toggle, self.window.inputs[f"{mode}_live_preview"])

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
        self.coordinate_system_selectors = {}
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


class _CoordinateSelectorProbe:
    def __init__(self) -> None:
        self.labels = {}

    def refresh_labels(self, labels: dict[str, str]) -> None:
        self.labels = dict(labels)


class _CoordinateLanguageApp(SimpleNamespace):
    def __init__(self) -> None:
        super().__init__(
            current_language="EN",
            coordinate_system_selectors={"Gradient": _CoordinateSelectorProbe()},
            _coord_notes={"Gradient": _LabelProbe()},
            inputs={"Gradient_bound": _TextControl("Cuboid")},
        )


def _meta() -> dict:
    return {"row": _RowProbe(), "label": _LabelProbe()}


if __name__ == "__main__":
    unittest.main()
