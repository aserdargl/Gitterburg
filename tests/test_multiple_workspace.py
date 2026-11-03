from __future__ import annotations

import unittest
import weakref
from pathlib import Path

import numpy as np
import shiboken6
from PySide6.QtWidgets import QApplication, QCheckBox

from core.analysis import MeshStats
from mode_catalog import MAIN_TABS, MODE_TITLES, NON_GENERATIVE_MODES, PLACEHOLDER_MODES, SUB_TABS
from services.mesh_auto_policy import with_auto_mesh_resolution
from services.mesh_auto_spacing_constants import AUTO_MESH_ACTIVE_KEY
from services.model_generation_settings import resolve_generation_resolution
from services.model_entities import GeneratedModel
from services.model_service import GenerationCancelledError
from services.model_service_constants import (
    DENSITY_CONTROL_MODE,
    FIELD_THICKNESS_KEY,
    THICKNESS_CONTROL_MODE_KEY,
)
from services.model_service_fields import current_generation_stage, set_generation_stage
from services.multiple_design_constants import (
    MULTIPLE_EMBEDDED_SEQUENTIAL_STATE_KEY,
    MULTIPLE_CHAIN_GRADIENT_THICKNESS_KEY,
    MULTIPLE_MAIN_TAB,
    MULTIPLE_GRID_X_KEY,
    MULTIPLE_GRID_Y_KEY,
    MULTIPLE_GRID_Z_KEY,
    MULTIPLE_MODE,
    MULTIPLE_OVERLAY_MODE,
    MULTIPLE_OVERLAY_MODE_KEY,
    MULTIPLE_OVERLAY_REGIONS_KEY,
    MULTIPLE_REGION_FACE_INDICES_KEY,
    MULTIPLE_REGION_SUBREGIONS_KEY,
    MULTIPLE_SAMPLE_COLOR_KEY,
    MULTIPLE_SAMPLE_DENSITY_KEY,
    MULTIPLE_SAMPLE_FAMILY_KEY,
    MULTIPLE_SAMPLE_NAME_KEY,
    MULTIPLE_SAMPLE_ORIGIN_AUTO,
    MULTIPLE_SAMPLE_ORIGIN_MANUAL,
    MULTIPLE_SAMPLE_ORIGIN_MODE_KEY,
    MULTIPLE_SAMPLE_ORIGIN_X_KEY,
    MULTIPLE_SAMPLE_ORIGIN_Y_KEY,
    MULTIPLE_SAMPLE_ORIGIN_Z_KEY,
    MULTIPLE_SAMPLE_POROSITY_KEY,
    MULTIPLE_SELECTION_HIGHLIGHT_INPUT_KEY,
    MULTIPLE_SAMPLE_SPACING_KEY,
    MULTIPLE_SAMPLE_SOLID_VOLUME_KEY,
    MULTIPLE_SAMPLE_SURFACE_AREA_KEY,
    MULTIPLE_SAMPLE_STRUCTURE_KEY,
    MULTIPLE_SAMPLE_MESH_KEY,
    MULTIPLE_SAMPLE_MODE_INPUTS_KEY,
    MULTIPLE_SAMPLE_MODE_VALUES_KEY,
    MULTIPLE_SAMPLE_OPERATION_CHAIN_KEY,
    MULTIPLE_SAMPLE_OPERATION_CHAIN_VALUES_KEY,
    MULTIPLE_SAMPLE_VARIANT_KEY,
    MULTIPLE_SAMPLE_VARIANT_NORMAL,
    MULTIPLE_SAMPLE_VALUES_KEY,
    MULTIPLE_SPACING_INPUT_KEY,
    MULTIPLE_VARIANT_HIDDEN_SECTIONS,
)
from services.merge_methods.no_merge_constants import NO_MERGE_DISPLAY_NAME
from services.multiple_design_model import generate_multiple_model
from services.multiple_sample_selection import multiple_sample_index_for_face
from services.multiple_viewport_selection import MultipleViewportSelectionController
from ui_components.main_window_mode_state_mixin import MainWindowModeStateMixin
from ui_components.main_window_mode_value_mixin import MainWindowModeValueMixin
from ui_components.left_panel_state_mixin import LeftPanelStateMixin
from ui_components.mode_value_collectors import STRUCTURE_DENSITY_PROPERTY
from ui_components.multiple_page import MultiplePageMixin, _MultipleEmbeddedModeApp


class MultipleWorkspaceTest(unittest.TestCase):
    """Regression coverage for the Multiple sample workspace."""

    def test_multiple_tab_is_after_porous(self) -> None:
        """Multiple must be a dedicated main tab immediately after Porous."""
        tab_ids = [tab_id for tab_id, _label in MAIN_TABS]
        self.assertEqual(MULTIPLE_MAIN_TAB, tab_ids[tab_ids.index("porous") + 1])
        self.assertEqual([MULTIPLE_MODE], SUB_TABS[MULTIPLE_MAIN_TAB])
        self.assertEqual(MULTIPLE_MODE, MODE_TITLES[MULTIPLE_MODE])

    def test_multiple_stays_on_generate_path(self) -> None:
        """Multiple must not fall back to placeholder or diagnostic behavior."""
        self.assertNotIn(MULTIPLE_MODE, NON_GENERATIVE_MODES)
        self.assertNotIn(MULTIPLE_MODE, PLACEHOLDER_MODES)
        source = Path("ui_components/mode_pages.py").read_text(encoding="utf-8")
        registry = Path("ui_components/mode_page_registry.py").read_text(encoding="utf-8")
        self.assertIn("MultiplePageMixin", source)
        self.assertIn('exact_route(MULTIPLE_MODE, "_create_multiple_page")', registry)
        source = Path("ui_components/multiple_page.py").read_text(encoding="utf-8")
        self.assertIn("_add_multiple_properties_group(layout)", source)

    def test_multiple_grid_tools_use_shared_compact_stepper(self) -> None:
        """Multiple Properties X/Y/Z controls must retain the compact stepper."""
        source = Path("ui_components/multiple_page.py").read_text(encoding="utf-8")
        properties = source.split("def _add_multiple_properties_group", 1)[1].split("def _add_grid_tool", 1)[0]
        grid_block = source.split("def _add_grid_tool", 1)[1].split("def _add_multiple_toolbar_combo", 1)[0]
        self.assertIn('("Z", "multiple_grid_z")', properties)
        self.assertIn("from ui_components.numeric_stepper import NumericStepper", source)
        self.assertIn("NumericStepper(1, maximum", grid_block)
        self.assertIn("MULTIPLE_GRID_STEPPER_WIDTH", grid_block)
        self.assertNotIn("QSpinBox()", grid_block)

    def test_multiple_dimensions_live_in_geometry_parameters(self) -> None:
        """Multiple dimensions must not move back under the sample settings group."""
        source = Path("ui_components/multiple_page.py").read_text(encoding="utf-8")
        geometry_block = source.split("def _add_multiple_sample_group", 1)[0]
        sample_block = source.split("def _add_multiple_sample_group", 1)[1].split("def _add_multiple_porous_group", 1)[0]
        expected_order = (
            '"Multiple_lx", "Length (X)"',
            '"Multiple_ly", "Width (Y)"',
            '"Multiple_lz", "Height (Z)"',
            '"Multiple_origin_x", "Position X"',
            '"Multiple_origin_y", "Position Y"',
            '"Multiple_origin_z", "Position Z"',
            'MULTIPLE_SPACING_INPUT_KEY, "Spacing Between"',
        )
        positions = [geometry_block.index(item) for item in expected_order]
        self.assertEqual(sorted(positions), positions)
        self.assertNotIn('"Multiple_lx"', sample_block)
        self.assertNotIn('"Multiple_spacing"', sample_block)

    def test_multiple_spacing_uses_signed_validator_path(self) -> None:
        """Multiple spacing must not fall back to the positive mesh-spacing validator."""
        source = Path("ui_components/mode_page_fields_mixin.py").read_text(encoding="utf-8")
        validator_block = source.split("def _numeric_input_validator", 1)[1].split("def _signed_numeric_validator", 1)[0]
        self.assertIn("self._is_multiple_spacing_input(key)", validator_block)
        self.assertLess(validator_block.index("_is_multiple_spacing_input"), validator_block.index("_is_mesh_spacing_input"))

    def test_family_and_cell_definition_only_live_in_multiple(self) -> None:
        """Structure family and cell definition controls must not return to shared pages."""
        multiple_source = Path("ui_components/multiple_page.py").read_text(encoding="utf-8")
        self.assertIn('"Multiple_family", "Structure Family"', multiple_source)
        self.assertIn('"Multiple_structure", "Cell Definition"', multiple_source)

        for path in (
            Path("ui_components/mode_pages.py"),
            Path("ui_components/custom_pages.py"),
            Path("ui_components/porous_pages.py"),
            Path("ui_components/main_window_mode_state_mixin.py"),
        ):
            source = path.read_text(encoding="utf-8")
            self.assertNotIn("add_geometry_parameter_selector", source)
            self.assertNotIn("sync_geometry_parameter_selector", source)

    def test_multiple_porous_parameters_are_contextual(self) -> None:
        """Multiple porous-only controls must stay hidden outside porous structures."""
        source = Path("ui_components/multiple_page.py").read_text(encoding="utf-8")
        self.assertIn('self._add_multiple_porous_group(layout)', source)
        self.assertIn('self.app.multiple_porous_group = group', source)
        self.assertIn('self._multiple_structure_combo().currentTextChanged.connect', source)
        self.assertIn('group.setVisible(is_porous)', source)
        self.assertIn('"Multiple_seed_count", is_porous and structure != "Stochastic Foam"', source)
        self.assertIn('"Multiple_smoothing_sigma", is_porous and structure == "Stochastic Foam"', source)

    def test_multiple_variant_controls_precede_equations(self) -> None:
        """Transformation buttons must stay ungrouped before Definitions and Equations."""
        source = Path("ui_components/multiple_page.py").read_text(encoding="utf-8")
        create_block = source.split("def _create_multiple_page", 1)[1].split("def _ensure_multiple_state", 1)[0]
        self.assertLess(create_block.index("_add_multiple_variant_buttons"), create_block.index("_add_multiple_equation_group"))
        self.assertLess(create_block.index("_add_multiple_variant_content"), create_block.index("_add_multiple_equation_group"))
        self.assertNotIn('"Sample Variant"', source)
        constants = Path("services/multiple_design_constants.py").read_text(encoding="utf-8")
        self.assertIn('MULTIPLE_SAMPLE_VARIANT_HYBRID = "Hybrid"', constants)
        self.assertIn('MULTIPLE_SAMPLE_VARIANTS = ("Gradient", MULTIPLE_SAMPLE_VARIANT_HYBRID, "Anisotropic", "Hierarchic")', constants)

    def test_multiple_variant_content_reuses_mode_pages(self) -> None:
        """Multiple variant settings must come from the real sub-tab builders."""
        source = Path("ui_components/multiple_page.py").read_text(encoding="utf-8")
        self.assertIn("builder.create_mode_page(mode)", source)
        self.assertIn("meta.get(\"equation_group\")", source)
        self.assertNotIn('"Multiple_gradient_axis"', source)
        self.assertNotIn('"Multiple_hybrid_secondary"', source)

    def test_multiple_default_samples_keep_normal_generation_path(self) -> None:
        """Old Multiple samples must not silently become transformation modes."""
        calls = []
        generate_multiple_model({MULTIPLE_SAMPLE_VALUES_KEY: [_sample("tpms", "Gyroid")]}, _fake_generator(calls))
        self.assertEqual(["Normal"], [call[0] for call in calls])

    def test_multiple_selected_variants_drive_generation_mode(self) -> None:
        """Selected Multiple variant buttons must call the matching generator path."""
        variants = ("Gradient", "Hybrid", "Anisotropic", "Hierarchic")
        samples = [_sample("tpms", "Gyroid") | {MULTIPLE_SAMPLE_VARIANT_KEY: variant} for variant in variants]
        calls = []
        generate_multiple_model({MULTIPLE_SAMPLE_VALUES_KEY: samples}, _fake_generator(calls))
        self.assertEqual(list(variants), [call[0] for call in calls])
        self.assertTrue(calls[0][1]["grad_z"])
        self.assertIn("structures", calls[1][1])
        self.assertEqual(1.5, calls[2][1]["cell_x"])
        self.assertEqual("Gyroid", calls[3][1]["tpms_secondary"])

    def test_multiple_chain_keeps_hybrid_mode_with_gradient_modifier(self) -> None:
        """Hybrid then Gradient must not fall back to generating only Gradient."""
        sample = _sample("tpms", "Gyroid") | {
            MULTIPLE_SAMPLE_OPERATION_CHAIN_KEY: ["Hybrid", "Gradient"],
            MULTIPLE_SAMPLE_OPERATION_CHAIN_VALUES_KEY: {
                "Hybrid": {"merge_axis": "X", "structures": [{"name": "A"}], "merge_regions": []},
                "Gradient": {"gradient_mode": "density", "grad_x": True, "x_start": 80.0, "x_end": 20.0},
            },
        }
        calls = []
        generate_multiple_model({MULTIPLE_SAMPLE_VALUES_KEY: [sample]}, _fake_generator(calls))

        self.assertEqual("Hybrid", calls[0][0])
        self.assertTrue(calls[0][1]["grad_x"])
        self.assertEqual("X", calls[0][1]["merge_axis"])
        self.assertTrue(calls[0][1][MULTIPLE_CHAIN_GRADIENT_THICKNESS_KEY])

    def test_multiple_chain_values_store_real_embedded_mode_values(self) -> None:
        """Chain state must not restore the old single selected variant payload."""
        page = _multiple_page_probe()
        page.app.multiple_operation_chain = ["Hybrid", "Gradient"]
        page.app.multiple_variant_contexts = {
            "Hybrid": {"app": _FakeEmbeddedVariant({"hy_cell": "2.6"})},
            "Gradient": {"app": _FakeEmbeddedVariant({"g_cell": "1.8"})},
        }
        page._embedded_mode_values = lambda mode: {"mode": mode}

        values = page._multiple_variant_values()

        self.assertEqual(["Hybrid", "Gradient"], values[MULTIPLE_SAMPLE_OPERATION_CHAIN_KEY])
        self.assertEqual({"mode": "Hybrid"}, values[MULTIPLE_SAMPLE_OPERATION_CHAIN_VALUES_KEY]["Hybrid"])
        self.assertEqual({"mode": "Gradient"}, values[MULTIPLE_SAMPLE_OPERATION_CHAIN_VALUES_KEY]["Gradient"])

    def test_multiple_hybrid_overlay_uses_hybrid_colors_over_sample_color(self) -> None:
        """Multiple Hybrid regions must not fall back to the sample swatch color."""
        sample = _sample("tpms", "Gyroid", "#00FF00") | {MULTIPLE_SAMPLE_VARIANT_KEY: "Hybrid"}
        model = generate_multiple_model({MULTIPLE_SAMPLE_VALUES_KEY: [sample]}, _hybrid_overlay_generator)
        region = model.overlay_info[MULTIPLE_OVERLAY_REGIONS_KEY][0]
        subregions = region[MULTIPLE_REGION_SUBREGIONS_KEY]

        self.assertEqual("#00FF00", region[MULTIPLE_SAMPLE_COLOR_KEY])
        self.assertEqual(["#E53935", "#1E88E5"], [item["color"] for item in subregions])
        self.assertNotIn("#00FF00", [item["color"] for item in subregions])
        self.assertTrue(all(item[MULTIPLE_REGION_FACE_INDICES_KEY] for item in subregions))

    def test_multiple_variant_uses_stored_subtab_values(self) -> None:
        """Full embedded sub-tab values must override the old compact fallback."""
        sample = _sample("tpms", "Gyroid") | {
            MULTIPLE_SAMPLE_VARIANT_KEY: "Anisotropic",
            MULTIPLE_SAMPLE_MODE_VALUES_KEY: {"cell_x": 2.2, "cell_y": 2.3, "cell_z": 2.4},
        }
        calls = []
        generate_multiple_model({MULTIPLE_SAMPLE_VALUES_KEY: [sample]}, _fake_generator(calls))
        self.assertEqual(2.2, calls[0][1]["cell_x"])
        self.assertEqual(2.3, calls[0][1]["cell_y"])
        self.assertEqual(2.4, calls[0][1]["cell_z"])
        self.assertEqual(0.5, calls[0][1][MULTIPLE_SAMPLE_MESH_KEY])

    def test_multiple_variant_keeps_selected_sample_mesh_over_stored_mode_mesh(self) -> None:
        """Hybrid-like stored values must not restore an old embedded mesh value."""
        sample = _sample("tpms", "Gyroid") | {
            MULTIPLE_SAMPLE_VARIANT_KEY: "Hybrid",
            MULTIPLE_SAMPLE_MESH_KEY: 0.12,
            MULTIPLE_SAMPLE_MODE_VALUES_KEY: {MULTIPLE_SAMPLE_MESH_KEY: 0.9, "merge_axis": "X", "structures": []},
        }
        calls = []
        generate_multiple_model({MULTIPLE_SAMPLE_VALUES_KEY: [sample]}, _fake_generator(calls))
        self.assertEqual(0.12, calls[0][1][MULTIPLE_SAMPLE_MESH_KEY])

    def test_multiple_variant_selection_opens_inline_group(self) -> None:
        """Variant buttons must open the shared left-column collapsible editor."""
        page = _multiple_page_probe()
        page.app.multiple_variant_buttons = {"Gradient": _FakeButton(), "Hybrid": _FakeButton()}
        page.app.multiple_variant_groups = {"Gradient": _FakeGroup(), "Hybrid": _FakeGroup()}
        page._set_multiple_variant("Hybrid")
        self.assertFalse(page.app.multiple_variant_groups["Gradient"].checked)
        self.assertFalse(page.app.multiple_variant_groups["Gradient"].visible)
        self.assertTrue(page.app.multiple_variant_groups["Hybrid"].checked)
        self.assertTrue(page.app.multiple_variant_groups["Hybrid"].visible)

    def test_multiple_variant_content_is_available_when_surface_is_visible(self) -> None:
        """Multiple must keep collapsible variant editors available in the left column."""
        page = _multiple_page_probe()
        page.app.multiple_variant_button_row = _FakePanel()
        page.app.multiple_variant_content = _FakePanel()

        page._set_multiple_variant_surface_visible(True)

        self.assertTrue(page.app.multiple_variant_button_row.visible)
        self.assertTrue(page.app.multiple_variant_content.visible)

    def test_multiple_variant_button_selects_inline_group(self) -> None:
        """Variant button clicks must select the variant without opening a dialog."""
        page = _multiple_page_probe()
        page.app.multiple_variant_buttons = {"Gradient": _FakeButton(), "Hybrid": _FakeButton()}
        page.app.multiple_variant_groups = {"Gradient": _FakeGroup(), "Hybrid": _FakeGroup()}
        page.app.multiple_variant_contexts = {"Hybrid": {"app": _FakeEmbeddedVariant({"hy_cell": "2.6"})}}

        page._on_multiple_variant_button_clicked("Hybrid")

        self.assertEqual("Hybrid", page.app.multiple_selected_variant)
        self.assertTrue(page.app.multiple_variant_buttons["Hybrid"].checked)
        self.assertTrue(page.app.multiple_variant_groups["Hybrid"].checked)
        self.assertEqual("Hybrid", page.app.multiple_samples[0][MULTIPLE_SAMPLE_VARIANT_KEY])
        self.assertEqual("2.6", page.app.multiple_samples[0][MULTIPLE_SAMPLE_MODE_INPUTS_KEY]["Hybrid"]["hy_cell"])

    def test_multiple_variant_button_is_active_when_inline_group_opens(self) -> None:
        """Opening a Multiple variant group must color the selected button immediately."""
        page = _multiple_page_probe()
        page.app.multiple_variant_buttons = {"Hybrid": _FakeButton()}
        page.app.multiple_variant_groups = {"Hybrid": _FakeGroup()}

        page._on_multiple_variant_button_clicked("Hybrid")

        self.assertTrue(page.app.multiple_variant_buttons["Hybrid"].checked)
        self.assertTrue(page.app.multiple_variant_groups["Hybrid"].checked)

    def test_multiple_active_variant_button_toggles_inline_group(self) -> None:
        """Clicking an active variant button must collapse the inline settings without clearing selection."""
        page = _multiple_page_probe()
        page.app.multiple_variant_buttons = {"Hybrid": _FakeButton()}
        page.app.multiple_variant_groups = {"Hybrid": _FakeGroup()}
        page._set_multiple_variant("Hybrid")

        page._on_multiple_variant_button_clicked("Hybrid")

        self.assertEqual("Hybrid", page.app.multiple_selected_variant)
        self.assertTrue(page.app.multiple_variant_buttons["Hybrid"].checked)
        self.assertFalse(page.app.multiple_variant_groups["Hybrid"].checked)

    def test_multiple_variant_dialog_path_is_removed(self) -> None:
        """Variant settings must not restore the separate dialog/window path."""
        source = Path("ui_components/multiple_page.py").read_text(encoding="utf-8")
        constants = Path("services/multiple_design_constants.py").read_text(encoding="utf-8")

        self.assertNotIn("_exec_multiple_variant_dialog", source)
        self.assertNotIn("_create_multiple_variant_dialog", source)
        self.assertNotIn("_multiple_variant_dialog_scroll", source)
        self.assertNotIn("_return_multiple_variant_panel", source)
        self.assertNotIn("_multiple_variant_dialog_sample_selector", source)
        self.assertNotIn("_multiple_variant_dialog_sample_combo", source)
        self.assertNotIn("_on_multiple_variant_dialog_sample_changed", source)
        self.assertNotIn("_multiple_variant_dialog_allows_sample_selection", source)
        self.assertNotIn("MULTIPLE_DIALOG_SAMPLE_LABEL", constants)
        self.assertNotIn("MULTIPLE_DIALOG_SAMPLE_WIDTH", constants)

    def test_multiple_variant_inline_group_omits_shared_geometry_groups(self) -> None:
        """Embedded shared geometry groups must not return to Multiple variant editors."""
        page = _multiple_page_probe()
        unit_cell_group = object()
        sample_group = object()
        live_group = object()
        equation_group = object()
        parameters = object()
        proxy = type(
            "Proxy",
            (),
            {
                "page_meta": {
                    "Anisotropic": {
                        "section_titles": {
                            "unit_cell": unit_cell_group,
                            "sample": sample_group,
                            "live": live_group,
                            "equation": equation_group,
                        },
                        "groups": [unit_cell_group, sample_group, parameters, live_group, equation_group],
                    }
                }
            },
        )()

        self.assertEqual([parameters], page._embedded_mode_groups(proxy, "Anisotropic"))

    def test_multiple_variant_hidden_sections_lock_dimensions_out(self) -> None:
        """Multiple variant hidden sections must include the old Dimensions path."""
        self.assertEqual({"sample", "unit_cell", "live", "equation"}, set(MULTIPLE_VARIANT_HIDDEN_SECTIONS))

    def test_gradient_multiple_variant_keeps_gradient_controls(self) -> None:
        """Gradient variant must keep its Multiple-specific control host."""
        page = _multiple_page_probe()
        host = object()
        proxy = type("Proxy", (), {"_gradient_parameter_host": host})()

        self.assertEqual([host], page._embedded_mode_extra_widgets(proxy, "Gradient"))

    def test_gradient_multiple_variant_renames_gradient_host(self) -> None:
        """Gradient host must not keep the generic sub-tab title in Multiple."""
        page = _multiple_page_probe()
        host = _FakeTitleGroup()
        proxy = type("Proxy", (), {"_gradient_parameter_host": host})()

        page._apply_multiple_variant_extra_titles(proxy, "Gradient")

        self.assertEqual("Gradient Axes", host.title)

    def test_multiple_variant_pages_are_lazy_loaded(self) -> None:
        """Multiple must not build every embedded variant editor during page open."""
        source = Path("ui_components/multiple_page.py").read_text(encoding="utf-8")
        add_block = source.split("def _add_embedded_variant_page", 1)[1].split(
            "def _ensure_multiple_variant_loaded", 1
        )[0]
        ensure_block = source.split("def _ensure_multiple_variant_loaded", 1)[1].split(
            "def _variant_settings_widget", 1
        )[0]

        self.assertNotIn("builder.create_mode_page(mode)", add_block)
        self.assertIn("builder.create_mode_page(mode)", ensure_block)
        self.assertIn("multiple_variant_pending_inputs", source)

    def test_unloaded_multiple_variant_inputs_are_kept_pending(self) -> None:
        """Stored variant values must survive until the lazy editor is opened."""
        page = _multiple_page_probe()
        page.app.multiple_variant_contexts = {"Hybrid": {"loaded": False}}
        page.app.multiple_variant_pending_inputs = {}

        page._write_embedded_inputs("Hybrid", {"hy_cell": "2.6"})

        self.assertEqual({"hy_cell": "2.6"}, page._embedded_mode_inputs("Hybrid"))
        self.assertEqual({"hy_cell": "2.6"}, page.app.multiple_variant_pending_inputs["Hybrid"])

    def test_multiple_variant_second_click_does_not_clear_selection(self) -> None:
        """Clicking the active variant again must only collapse the inline group."""
        page = _multiple_page_probe()
        page.app.multiple_variant_buttons = {"Gradient": _FakeButton(), "Hybrid": _FakeButton()}
        page.app.multiple_variant_groups = {"Gradient": _FakeGroup(), "Hybrid": _FakeGroup()}
        page._set_multiple_variant("Gradient")
        page._on_multiple_variant_button_clicked("Gradient")
        self.assertEqual("Gradient", page.app.multiple_selected_variant)
        self.assertTrue(page.app.multiple_variant_buttons["Gradient"].checked)
        self.assertFalse(page.app.multiple_variant_groups["Gradient"].checked)

    def test_multiple_variant_deactivate_returns_selection_to_normal(self) -> None:
        """Right-click Deactivate path must be the only variant clearing path."""
        page = _multiple_page_probe()
        page.app.multiple_variant_buttons = {"Gradient": _FakeButton(), "Hybrid": _FakeButton()}
        page.app.multiple_variant_groups = {"Gradient": _FakeGroup(), "Hybrid": _FakeGroup()}
        page._set_multiple_variant("Gradient")

        page._deactivate_multiple_variant("Gradient")

        self.assertEqual(MULTIPLE_SAMPLE_VARIANT_NORMAL, page.app.multiple_selected_variant)
        self.assertFalse(page.app.multiple_variant_buttons["Gradient"].checked)
        self.assertFalse(page.app.multiple_variant_groups["Gradient"].checked)
        self.assertEqual(MULTIPLE_SAMPLE_VARIANT_NORMAL, page.app.multiple_samples[0][MULTIPLE_SAMPLE_VARIANT_KEY])

    def test_multiple_toolbar_does_not_restore_duplicate_or_clear(self) -> None:
        """Multiple controls must not restore removed Duplicate or Clear buttons."""
        source = Path("ui_components/multiple_page.py").read_text(encoding="utf-8")
        self.assertNotIn('"Duplicate"', source)
        self.assertNotIn('"Clear"', source)
        self.assertNotIn("_duplicate_multiple_sample", source)
        self.assertNotIn("_clear_selected_multiple_sample", source)

    def test_multiple_toolbar_chain_lives_between_color_and_add(self) -> None:
        """Chain must stay in Multiple Properties instead of a local variant patch."""
        source = Path("ui_components/multiple_page.py").read_text(encoding="utf-8")
        properties = source.split("def _add_multiple_properties_group", 1)[1].split("def _add_grid_tool", 1)[0]

        self.assertLess(properties.index("_add_multiple_color_tool"), properties.index("_add_multiple_chain_tool"))
        self.assertLess(properties.index("_add_multiple_chain_tool"), properties.index("_add_multiple_add_tool"))
        self.assertIn("material_color_button_style(C_BTN_GREEN)", source)

    def test_multiple_grid_values_update_grid_size_and_preview(self) -> None:
        """X/Y/Z grid controls must resize samples without a separate apply button."""
        page = _multiple_page_probe()
        page.app.multiple_grid_x_spin = _FakeSpin(2)
        page.app.multiple_grid_y_spin = _FakeSpin(2)
        page.app.multiple_grid_z_spin = _FakeSpin(2)
        page._on_multiple_grid_value_changed()
        self.assertEqual(2, page.app.multiple_grid_x)
        self.assertEqual(2, page.app.multiple_grid_y)
        self.assertEqual(2, page.app.multiple_grid_z)
        self.assertEqual(8, len(page.app.multiple_samples))
        self.assertEqual([(MULTIPLE_MODE, True)], page.app.run_generator_calls)

    def test_z_grid_added_samples_reuse_last_selected_parameters(self) -> None:
        """Z-added samples must not fall back to default sample parameters."""
        page = _multiple_page_probe()
        _set_multiple_controls(page, "S1", "Schwarz P", "44", "2.5", "0.21")
        page.app.inputs["Multiple_lx"].setText("7")
        page.app.inputs["Multiple_ly"].setText("8")
        page.app.inputs["Multiple_lz"].setText("9")
        page.app.multiple_grid_x_spin = _FakeSpin(1)
        page.app.multiple_grid_y_spin = _FakeSpin(1)
        page.app.multiple_grid_z_spin = _FakeSpin(3)

        page._on_multiple_grid_value_changed()

        added = page.app.multiple_samples[2]
        self.assertEqual("Schwarz P", added[MULTIPLE_SAMPLE_STRUCTURE_KEY])
        self.assertEqual((44.0, 2.5, 0.21), (added["density"], added["cell"], added[MULTIPLE_SAMPLE_MESH_KEY]))
        self.assertEqual((7.0, 8.0, 9.0), (added["length"], added["width"], added["height"]))
        self.assertEqual(MULTIPLE_SAMPLE_ORIGIN_AUTO, added[MULTIPLE_SAMPLE_ORIGIN_MODE_KEY])

    def test_multiple_toolbar_does_not_restore_apply_grid(self) -> None:
        """Multiple toolbar must not restore the old Apply Grid button path."""
        source = Path("ui_components/multiple_page.py").read_text(encoding="utf-8")
        constants = Path("services/multiple_design_constants.py").read_text(encoding="utf-8")
        self.assertNotIn("Apply Grid", source + constants)
        self.assertNotIn("_apply_multiple_grid_from_tools", source)

    def test_multiple_porous_values_match_selected_structure(self) -> None:
        """Multiple generation should only pass porous parameters used by the structure."""
        stochastic = _sample("porous", "Stochastic Foam") | {"smoothing_sigma": 2.1, "seed_count": 77}
        voronoi = _sample("porous", "Voronoi Cell") | {"smoothing_sigma": 2.1, "seed_count": 77}
        calls = []
        generate_multiple_model({MULTIPLE_SAMPLE_VALUES_KEY: [stochastic, voronoi]}, _fake_generator(calls))
        self.assertIn("foam_sigma", calls[0][1])
        self.assertNotIn("seed_count", calls[0][1])
        self.assertIn("seed_count", calls[1][1])
        self.assertNotIn("foam_sigma", calls[1][1])

    def test_multiple_model_offsets_samples_side_by_side(self) -> None:
        """Combined preview must keep independent samples separated along X."""
        values = {
            MULTIPLE_SAMPLE_SPACING_KEY: 2.0,
            MULTIPLE_SAMPLE_VALUES_KEY: [_sample("tpms", "Gyroid"), _sample("porous", "Stochastic Foam")],
        }
        calls = []
        model = generate_multiple_model(values, _fake_generator(calls))
        self.assertEqual(["Normal", "Stochastic Foam"], [call[0] for call in calls])
        self.assertEqual((6, 3), model.vertices.shape)
        self.assertEqual((2, 3), model.faces.shape)
        self.assertGreaterEqual(float(model.vertices[3:, 0].min()), 3.0)
        self.assertEqual(2, model.profile["multiple_sample_count"])

    def test_multiple_profile_keeps_each_sample_technical_stats(self) -> None:
        """Sample summaries must keep per-object technical values for the status bar."""
        values = {MULTIPLE_SAMPLE_VALUES_KEY: [_named_sample("S1"), _named_sample("S2")]}
        model = generate_multiple_model(values, _fake_generator([]))
        summaries = model.profile["multiple_samples"]

        self.assertEqual(["S1", "S2"], [item[MULTIPLE_SAMPLE_NAME_KEY] for item in summaries])
        for key in (
            MULTIPLE_SAMPLE_DENSITY_KEY,
            MULTIPLE_SAMPLE_POROSITY_KEY,
            MULTIPLE_SAMPLE_SURFACE_AREA_KEY,
            MULTIPLE_SAMPLE_SOLID_VOLUME_KEY,
        ):
            self.assertIn(key, summaries[0])

    def test_multiple_model_uses_grid_rows_and_sample_colors(self) -> None:
        """Grid settings must produce row offsets and preserve per-sample colors."""
        values = {
            MULTIPLE_GRID_X_KEY: 2,
            MULTIPLE_GRID_Y_KEY: 2,
            MULTIPLE_SAMPLE_SPACING_KEY: 1.0,
            MULTIPLE_SAMPLE_VALUES_KEY: [
                _sample("tpms", "Gyroid", "#111111"),
                _sample("tpms", "Schwarz P", "#222222"),
                _sample("lattice", "BCC", "#333333"),
                _sample("porous", "Stochastic Foam", "#444444"),
            ],
        }
        model = generate_multiple_model(values, _fake_generator([]))
        regions = model.overlay_info["regions"]
        self.assertEqual(["#111111", "#222222", "#333333", "#444444"], [item["color"] for item in regions])
        self.assertEqual(2, model.profile["multiple_grid_x"])
        self.assertGreaterEqual(float(model.vertices[6:, 1].min()), 2.0)

    def test_multiple_model_uses_grid_layers(self) -> None:
        """Grid Z settings must not fall back to the old single-layer layout."""
        values = {
            MULTIPLE_GRID_X_KEY: 1,
            MULTIPLE_GRID_Y_KEY: 1,
            MULTIPLE_GRID_Z_KEY: 2,
            MULTIPLE_SAMPLE_SPACING_KEY: 1.0,
            MULTIPLE_SAMPLE_VALUES_KEY: [_sample("tpms", "Gyroid"), _sample("tpms", "Schwarz P")],
        }
        model = generate_multiple_model(values, _fake_generator([]))
        self.assertEqual(2, model.profile["multiple_grid_z"])
        self.assertGreaterEqual(float(model.vertices[3:, 2].min()), 1.0)

    def test_multiple_manual_origin_overrides_grid_offset(self) -> None:
        """Manual sample coordinates must not be replaced by the old grid path."""
        placed = _sample("tpms", "Schwarz P") | {
            MULTIPLE_SAMPLE_ORIGIN_MODE_KEY: MULTIPLE_SAMPLE_ORIGIN_MANUAL,
            MULTIPLE_SAMPLE_ORIGIN_X_KEY: 10.0,
            MULTIPLE_SAMPLE_ORIGIN_Y_KEY: 20.0,
            MULTIPLE_SAMPLE_ORIGIN_Z_KEY: 30.0,
        }
        values = {MULTIPLE_GRID_X_KEY: 2, MULTIPLE_SAMPLE_VALUES_KEY: [_sample("tpms", "Gyroid"), placed]}
        model = generate_multiple_model(values, _fake_generator([]))
        second_sample = model.vertices[3:]
        self.assertEqual(10.0, float(second_sample[:, 0].min()))
        self.assertEqual(20.0, float(second_sample[:, 1].min()))
        self.assertEqual(30.0, float(second_sample[:, 2].min()))

    def test_multiple_auto_origin_uses_spacing_when_origin_values_exist(self) -> None:
        """Automatic placement must not fall back to stale per-sample origins."""
        sample = _sample("tpms", "Gyroid") | {
            MULTIPLE_SAMPLE_ORIGIN_MODE_KEY: MULTIPLE_SAMPLE_ORIGIN_AUTO,
            MULTIPLE_SAMPLE_ORIGIN_X_KEY: 100.0,
        }
        values = {MULTIPLE_SAMPLE_SPACING_KEY: 0.25, MULTIPLE_SAMPLE_VALUES_KEY: [sample, sample]}
        model = generate_multiple_model(values, _fake_generator([]))
        self.assertEqual(1.25, float(model.vertices[3:, 0].min()))

    def test_multiple_negative_spacing_overlaps_automatic_samples(self) -> None:
        """Negative Multiple spacing must not fall back to the old zero-clamp path."""
        values = {
            MULTIPLE_SAMPLE_SPACING_KEY: -0.25,
            MULTIPLE_SAMPLE_VALUES_KEY: [_sample("tpms", "Gyroid"), _sample("tpms", "Schwarz P")],
        }
        model = generate_multiple_model(values, _fake_generator([]))
        self.assertEqual(0.75, float(model.vertices[3:, 0].min()))

    def test_spacing_change_recomputes_automatic_multiple_origins(self) -> None:
        """Spacing edits must not leave the old default origin path active."""
        page = _multiple_page_probe()
        page.app.inputs[MULTIPLE_SPACING_INPUT_KEY].setText("0.25")
        page._prepare_multiple_samples_for_generation()
        self.assertEqual(1.25, page.app.multiple_samples[1][MULTIPLE_SAMPLE_ORIGIN_X_KEY])

    def test_restored_zero_spacing_is_initial_multiple_spacing_source(self) -> None:
        """Restored zero spacing must not fall back to the old 1 mm input default."""
        page = _multiple_page_probe()
        page.app.multiple_sample_spacing = 0.0
        page.app.inputs[MULTIPLE_SPACING_INPUT_KEY].setText("1")

        self.assertEqual(0.0, page._initial_multiple_spacing_value())

    def test_pending_multiple_spacing_seeds_page_before_input_default(self) -> None:
        """Pending restored spacing must be used before the page writes 1 mm."""
        page = _multiple_page_probe()
        page.app._left_panel_restored_multiple_state = {MULTIPLE_SAMPLE_SPACING_KEY: 2.75}
        page.app.multiple_sample_spacing = 1.0

        page._ensure_multiple_state()

        self.assertEqual(2.75, page.app.multiple_sample_spacing)

    def test_spacing_text_change_updates_saved_multiple_spacing(self) -> None:
        """Spacing edits must update the central value before focus leaves the field."""
        page = _multiple_page_probe()

        page._on_multiple_spacing_text_changed("2.75")

        self.assertEqual(2.75, page.app.multiple_sample_spacing)

    def test_multiple_spacing_save_uses_restored_value_without_widget(self) -> None:
        """Spacing persistence must not restore the old default when the widget is absent."""
        app = _LeftPanelMultipleSpacingProbe()
        app.multiple_sample_spacing = 0.25

        self.assertEqual(0.25, app._left_panel_multiple_spacing_value())

    def test_multiple_generation_keeps_only_mesh_parts_before_assembly(self) -> None:
        """Multiple must not keep full GeneratedModel objects until final assembly."""
        source = Path("services/multiple_design_model.py").read_text(encoding="utf-8")
        self.assertIn("MultipleSamplePart", source)
        self.assertNotIn("models = [_generate_sample", source)
        self.assertNotIn("_assemble_multiple_model(models", source)

    def test_multiple_releases_sample_fields_before_generating_next(self) -> None:
        """Each sample's generation fields are freed before the next sample starts."""
        values = {MULTIPLE_SAMPLE_VALUES_KEY: [_named_sample("A"), _named_sample("B")]}
        model_refs, field_refs, calls = [], [], []

        def generate(mode, values, mesh_override, point_budget, cancel_check, is_preview):
            self.assertTrue(all(reference() is None for reference in model_refs + field_refs))
            calls.append(mode)
            model = _model()
            model.solid_signed_field = np.ones((8, 8, 8), dtype=np.float32)
            model_refs.append(weakref.ref(model))
            field_refs.append(weakref.ref(model.solid_signed_field))
            return model

        model = generate_multiple_model(values, generate)
        self.assertEqual(2, len(calls))
        self.assertEqual(2, model.profile["multiple_sample_count"])
        self.assertTrue(all(reference() is None for reference in model_refs + field_refs))

    def test_auto_mesh_generates_every_sample_at_full_resolution(self) -> None:
        """Unselected samples must receive the same full Auto Mesh policy."""
        samples = [_named_sample("A"), _named_sample("B"), _named_sample("C")]
        samples[0]["mesh"] = 0.033
        samples[1]["mesh"] = samples[2]["mesh"] = 0.15
        samples[2]["cell"] = 0.5
        calls = []

        def generate(mode, values, mesh_override, point_budget, cancel_check, is_preview):
            self.assertFalse(is_preview)
            self.assertIsNone(point_budget)
            expected = with_auto_mesh_resolution(values)["mesh"]
            resolution = resolve_generation_resolution(values, mesh_override, point_budget, is_preview)
            self.assertAlmostEqual(expected, resolution.mesh_spacing_mm)
            self.assertTrue(values[AUTO_MESH_ACTIVE_KEY])
            calls.append(values["mesh"])
            return _model()

        generate_multiple_model(
            {MULTIPLE_SAMPLE_VALUES_KEY: samples, AUTO_MESH_ACTIVE_KEY: True}, generate,
        )
        self.assertEqual(3, len(calls))
        self.assertAlmostEqual(calls[0], calls[1])
        self.assertLess(calls[2], calls[1])
        self.assertEqual(0.15, samples[1]["mesh"])

    def test_manual_mesh_keeps_each_sample_resolution(self) -> None:
        """Manual mesh values are honored for every sample during full generation."""
        samples = [_named_sample("A") | {"mesh": 0.04}, _named_sample("B") | {"mesh": 0.06}]
        calls = []

        def generate(mode, values, mesh_override, point_budget, cancel_check, is_preview):
            self.assertFalse(is_preview)
            self.assertNotIn(AUTO_MESH_ACTIVE_KEY, values)
            calls.append(values["mesh"])
            return _model()

        generate_multiple_model({MULTIPLE_SAMPLE_VALUES_KEY: samples}, generate)
        self.assertEqual([0.04, 0.06], calls)

    def test_multiple_generation_reports_current_sample_stage(self) -> None:
        """Sequential Multiple generation should expose the active sample index."""
        values = {MULTIPLE_SAMPLE_VALUES_KEY: [_named_sample("A"), _named_sample("B")]}
        stages = []

        def generate(mode, values, mesh_override, point_budget, cancel_check, is_preview):
            set_generation_stage("mesh extraction")
            stages.append(current_generation_stage())
            return _model()

        generate_multiple_model(values, generate)
        self.assertEqual(
            ["multiple sample 1/2: A | mesh extraction", "multiple sample 2/2: B | mesh extraction"],
            stages,
        )
        self.assertEqual("multiple assembly", current_generation_stage())

    def test_multiple_generation_stops_between_samples_when_cancelled(self) -> None:
        """Cancel requests should be honored before starting the next sample."""
        values = {MULTIPLE_SAMPLE_VALUES_KEY: [_named_sample("A"), _named_sample("B")]}
        calls = []

        with self.assertRaises(GenerationCancelledError):
            generate_multiple_model(values, _cancelling_generator(calls), cancel_check=lambda: bool(calls))

        self.assertEqual(1, len(calls))

    def test_loading_selected_sample_refreshes_sticky_mesh(self) -> None:
        """Sample selection must refresh the shared sticky mesh control."""
        page = _multiple_page_probe()
        page._load_multiple_sample(1)
        self.assertEqual("0.42", page.app.inputs["Multiple_mesh"].text())
        self.assertEqual(1, page.app.sync_sticky_mesh_calls)

    def test_generated_sample_selection_restores_owned_parameters(self) -> None:
        """Returning to S1 must reload S1 values instead of the last generated sample."""
        page = _multiple_page_probe()
        _set_multiple_controls(page, "S1", "Schwarz P", "22", "1.7", "0.11")
        page._prepare_multiple_samples_for_generation()

        page._select_multiple_sample(1)
        _set_multiple_controls(page, "S2", "Gyroid", "48", "2.4", "0.32")
        page._prepare_multiple_samples_for_generation()

        page._select_multiple_sample(0)
        self.assertEqual(("S1", "Schwarz P", "22.0", "1.7", "0.11"), _multiple_control_values(page))
        page._select_multiple_sample(1)
        self.assertEqual(("S2", "Gyroid", "48.0", "2.4", "0.32"), _multiple_control_values(page))

    def test_shared_multiple_geometry_applies_selected_dimensions_to_all_samples(self) -> None:
        """Same for all must apply selected geometry without changing sample identity."""
        page = _multiple_page_probe()
        page.app.multiple_shared_geometry_enabled = True
        _set_multiple_controls(page, "S1", "Schwarz P", "22", "1.7", "0.11")
        page.app.inputs["Multiple_lx"].setText("7")
        page.app.inputs["Multiple_ly"].setText("8")
        page.app.inputs["Multiple_lz"].setText("9")

        page._prepare_multiple_samples_for_generation()

        for sample in page.app.multiple_samples:
            self.assertEqual((22.0, 1.7, 7.0, 8.0, 9.0, 0.11), _sample_geometry(sample))
        self.assertEqual("S2", page.app.multiple_samples[1][MULTIPLE_SAMPLE_NAME_KEY])

    def test_disabled_shared_multiple_geometry_keeps_per_sample_dimensions(self) -> None:
        """Same for all OFF must not restore the old shared-geometry path."""
        page = _multiple_page_probe()
        page.app.multiple_shared_geometry_enabled = False
        _set_multiple_controls(page, "S1", "Gyroid", "22", "1.7", "0.11")
        page._prepare_multiple_samples_for_generation()
        page._select_multiple_sample(1)
        _set_multiple_controls(page, "S2", "Schwarz P", "48", "2.4", "0.32")

        page._prepare_multiple_samples_for_generation()

        self.assertNotEqual(
            _sample_geometry(page.app.multiple_samples[0]),
            _sample_geometry(page.app.multiple_samples[1]),
        )

    def test_shared_multiple_geometry_edits_do_not_generate_preview(self) -> None:
        """Same for all changes must wait for explicit Preview or Generate."""
        page = _multiple_page_probe()

        page._on_multiple_shared_geometry_toggled(True)
        page.app.inputs["Multiple_lx"].setText("7")
        page._on_multiple_shared_geometry_changed()

        self.assertEqual([], page.app.run_generator_calls)

    def test_multiple_rebuild_ignores_deleted_toggle_widgets(self) -> None:
        """Multiple page rebuild must not read deleted checkbox objects."""
        QApplication.instance() or QApplication([])
        page = _multiple_page_probe()
        page.app.multiple_shared_geometry_enabled = True
        page.app.multiple_selection_highlight_enabled = False
        page.app.multiple_shared_geometry_check = _deleted_checkbox(False)
        page.app.multiple_selection_highlight_check = _deleted_checkbox(True)

        self.assertTrue(page._is_shared_multiple_geometry_enabled())
        self.assertFalse(page._is_multiple_selection_highlight_enabled())

    def test_all_multiple_variant_inputs_are_saved_per_sample(self) -> None:
        """Hidden Multiple variant panels must not fall back to the last selected variant."""
        page = _multiple_page_probe()
        page.app.multiple_variant_contexts = {
            "Gradient": {"app": _FakeEmbeddedVariant({"g_cell": "1.8"})},
            "Hybrid": {"app": _FakeEmbeddedVariant({"hy_cell": "2.6"})},
        }
        page.app.multiple_selected_variant = "Hybrid"

        values = page._multiple_variant_values()

        self.assertEqual("2.6", values[MULTIPLE_SAMPLE_MODE_INPUTS_KEY]["Hybrid"]["hy_cell"])
        self.assertEqual("1.8", values[MULTIPLE_SAMPLE_MODE_INPUTS_KEY]["Gradient"]["g_cell"])

    def test_multiple_variant_restore_writes_each_variant_inputs(self) -> None:
        """Stored Multiple variant inputs must restore through the shared variant map."""
        page = _multiple_page_probe()
        gradient = _FakeEmbeddedVariant({})
        hybrid = _FakeEmbeddedVariant({})
        page.app.multiple_variant_contexts = {
            "Gradient": {"app": gradient},
            "Hybrid": {"app": hybrid},
        }
        page.app.multiple_selected_variant = "Hybrid"
        sample = {
            MULTIPLE_SAMPLE_VARIANT_KEY: "Hybrid",
            MULTIPLE_SAMPLE_MODE_INPUTS_KEY: {
                "Gradient": {"g_cell": "1.8"},
                "Hybrid": {"hy_cell": "2.6"},
            },
        }

        page._load_multiple_variant_values(sample)

        self.assertEqual("1.8", gradient.written["g_cell"])
        self.assertEqual("2.6", hybrid.written["hy_cell"])

    def test_multiple_gradient_does_not_store_empty_sequential_state(self) -> None:
        """Gradient variant inputs must not restore the old sequential layout path."""
        page = _multiple_page_probe()
        gradient = _FakeEmbeddedVariant({"g_cell": "1.8"})
        page.app.multiple_variant_contexts = {
            "Gradient": {"app": gradient, "builder": _FailingSequentialCaptureBuilder()},
        }

        values = page._embedded_mode_inputs("Gradient")

        self.assertNotIn(MULTIPLE_EMBEDDED_SEQUENTIAL_STATE_KEY, values)
        self.assertEqual("1.8", values["g_cell"])

    def test_multiple_gradient_ignores_legacy_sequential_state(self) -> None:
        """Legacy Gradient state must not rebuild a missing gradient sequence layout."""
        page = _multiple_page_probe()
        gradient = _FakeEmbeddedVariant({})
        builder = _FailingSequentialRebuildBuilder()
        page.app.multiple_variant_contexts = {"Gradient": {"app": gradient, "builder": builder}}

        page._write_embedded_inputs(
            "Gradient",
            {MULTIPLE_EMBEDDED_SEQUENTIAL_STATE_KEY: {"region_count": 2, "regions": [], "merge_regions": []}},
        )

        self.assertFalse(builder.rebuild_requested)

    def test_multiple_hybrid_sample_selection_restores_dynamic_cards(self) -> None:
        """Selecting S1 must rebuild its Hybrid cards instead of keeping S2 cards."""
        page = _multiple_page_probe()
        proxy = _MultipleEmbeddedModeApp(page.app, "Hybrid")
        builder = _FakeSequentialBuilder(proxy)
        context = {"app": proxy, "builder": builder}
        page.app.multiple_variant_contexts = {"Hybrid": context}

        page._write_embedded_inputs("Hybrid", _hybrid_mode_inputs("S2", 3, "55", "Smoothstep"))
        page._write_embedded_inputs("Hybrid", _hybrid_mode_inputs("S1", 2, "40", NO_MERGE_DISPLAY_NAME))

        self.assertEqual(2, builder.rebuilt_count)
        self.assertEqual("2", proxy.hybrid_count_input.text())
        self.assertEqual("40", proxy.hybrid_region_widgets[0]["density"].text())
        self.assertEqual(NO_MERGE_DISPLAY_NAME, proxy.hybrid_merge_widgets[0]["method"].currentData())

    def test_multiple_hybrid_restore_keeps_density_mode_after_generate(self) -> None:
        """Multiple Hybrid restore must not turn density cards back into thickness."""
        page = _multiple_page_probe()
        proxy = _MultipleEmbeddedModeApp(page.app, "Hybrid")
        widget = _fake_hybrid_region()
        state = {
            "density": 42.0,
            FIELD_THICKNESS_KEY: 0.9,
            THICKNESS_CONTROL_MODE_KEY: DENSITY_CONTROL_MODE,
        }

        page._apply_embedded_structure_state(proxy, widget, state, 0)

        self.assertTrue(widget["density_mode"].isChecked())
        self.assertEqual("42.0", widget["density"].text())
        self.assertEqual("42.0", widget["density"].property(STRUCTURE_DENSITY_PROPERTY))
        self.assertEqual("0.9", widget["density"].property(FIELD_THICKNESS_KEY))

    def test_sticky_mesh_change_stores_selected_multiple_sample(self) -> None:
        """Sticky mesh edits must update the selected sample before Generate."""
        source = Path("ui_components/main_window_mode_state_mixin.py").read_text(encoding="utf-8")
        sticky_block = source.split("def _on_sticky_mesh_changed", 1)[1].split("def _style_sticky_cad_mesh_button", 1)[0]
        self.assertIn("if self.current_mode == MULTIPLE_MODE:", sticky_block)
        self.assertIn("self._store_current_multiple_sample()", sticky_block)

    def test_multiple_generate_includes_all_samples_in_order(self) -> None:
        """Generate includes all samples regardless of the active selection."""
        app = _MultipleGenerationProbe()
        for selected in (0, 1):
            app.multiple_selected_index = selected
            app.run_generator(MULTIPLE_MODE)
        self.assertEqual([(MULTIPLE_MODE, ["S1", "S2"])] * 2, app.run_generator_calls)

    def test_add_sample_refreshes_multiple_preview(self) -> None:
        """Add must refresh the Multiple preview without requiring Generate."""
        page = _multiple_page_probe()
        page._add_multiple_sample()
        self.assertEqual([(MULTIPLE_MODE, True)], page.app.run_generator_calls)

    def test_multiple_preview_refresh_stays_inside_multiple_mode(self) -> None:
        """Sample edits must not generate from another active mode."""
        page = _multiple_page_probe()
        page.app.current_mode = "Normal"
        page._add_multiple_sample()
        self.assertEqual([], page.app.run_generator_calls)

    def test_multiple_face_pick_resolves_sample_index(self) -> None:
        """Mouse-picked faces must resolve through Multiple overlay ranges."""
        overlay = {
            MULTIPLE_OVERLAY_MODE_KEY: MULTIPLE_OVERLAY_MODE,
            MULTIPLE_OVERLAY_REGIONS_KEY: [
                {"start": 0, "end": 4},
                {"start": 4, "end": 9},
            ],
        }
        self.assertEqual(1, multiple_sample_index_for_face(overlay, 6))
        self.assertIsNone(multiple_sample_index_for_face(overlay, 12))

    def test_multiple_viewport_click_selects_sample_owner(self) -> None:
        """Viewport click selection must reuse the Multiple sample owner path."""
        owner = _FakeMultipleViewportOwner()
        controller = MultipleViewportSelectionController(owner, owner.interactor)
        controller.picker = _FakePicker(5)

        controller.on_left_button_press(None, None)
        controller.on_left_button_release(None, None)

        self.assertEqual([1], owner.page_builder.selected_indices)

    def test_multiple_viewport_drag_does_not_select_sample(self) -> None:
        """Camera drags must not restore a press-only Multiple selection path."""
        owner = _FakeMultipleViewportOwner()
        controller = MultipleViewportSelectionController(owner, owner.interactor)
        controller.picker = _FakePicker(5)

        controller.on_left_button_press(None, None)
        owner.interactor.event_position = (20, 20)
        controller.on_left_button_release(None, None)

        self.assertEqual([], owner.page_builder.selected_indices)

    def test_multiple_selection_highlight_tool_lives_before_color(self) -> None:
        """Multiple highlight must remain before Color in Multiple Properties."""
        source = Path("ui_components/multiple_page.py").read_text(encoding="utf-8")
        properties = source.split("def _add_multiple_properties_group", 1)[1].split("def _add_grid_tool", 1)[0]
        self.assertLess(
            properties.index("_add_multiple_selection_highlight_tool"),
            properties.index("_add_multiple_color_tool"),
        )
        self.assertIn("multiple_selection_highlight_enabled = True", source)
        self.assertIn("check.toggled.connect(self._on_multiple_selection_highlight_toggled)", source)

    def test_multiple_selected_region_highlight_is_centralized(self) -> None:
        """Selected Multiple region colors must use the shared highlight helper."""
        from services.multiple_selection_highlight import apply_selected_region_highlight

        colors = np.array([[100, 120, 140, 255], [50, 60, 70, 255]], dtype=np.uint8)
        owner = type("Owner", (), {"multiple_selected_index": 0, "multiple_selection_highlight_enabled": True})()
        apply_selected_region_highlight(colors, 0, 1, 0, owner)
        self.assertEqual([159, 171, 184], colors[0, :3].tolist())
        self.assertEqual([50, 60, 70], colors[1, :3].tolist())

    def test_multiple_selected_region_highlight_can_be_disabled(self) -> None:
        """Disabled toolbar tick must leave the old sample color unchanged."""
        from services.multiple_selection_highlight import apply_selected_region_highlight

        colors = np.array([[100, 120, 140, 255]], dtype=np.uint8)
        owner = type("Owner", (), {"multiple_selected_index": 0, "multiple_selection_highlight_enabled": False})()
        apply_selected_region_highlight(colors, 0, 1, 0, owner)
        self.assertEqual([100, 120, 140], colors[0, :3].tolist())

    def test_multiple_sample_selection_refreshes_active_highlight(self) -> None:
        """Selecting a sample must not wait for Generate to update the active highlight."""
        page = _multiple_page_probe()
        page.app.current_model = object()
        page._select_multiple_sample(1)
        self.assertEqual([False], page.app.render_settings_calls)

    def test_multiple_actor_region_highlight_uses_same_helper(self) -> None:
        """Actor region colors must not bypass the selected-sample highlight path."""
        from services.multiple_selection_highlight import selected_region_highlight_color

        owner = type("Owner", (), {"multiple_selected_index": 1, "multiple_selection_highlight_enabled": True})()
        color = selected_region_highlight_color("#6496C8", 1, owner, _FakePv)
        self.assertEqual("#9FBEDD", color)


def _sample(family: str, structure: str, color: str = "#3A6DB5") -> dict:
    return {
        MULTIPLE_SAMPLE_FAMILY_KEY: family,
        MULTIPLE_SAMPLE_STRUCTURE_KEY: structure,
        MULTIPLE_SAMPLE_COLOR_KEY: color,
        "length": 1.0,
        "width": 1.0,
        "height": 1.0,
        MULTIPLE_SAMPLE_MESH_KEY: 0.5,
    }


def _named_sample(name: str) -> dict:
    sample = _sample("tpms", "Gyroid")
    sample[MULTIPLE_SAMPLE_NAME_KEY] = name
    return sample


def _cancelling_generator(calls: list):
    def generate(_mode, _values, _mesh_override, _point_budget, _cancel_check, _is_preview):
        calls.append(_mode)
        return _model()

    return generate


def _fake_generator(calls: list):
    def generate(mode, values, _mesh_override, _point_budget, _cancel_check, _is_preview):
        calls.append((mode, values))
        return _model()

    return generate


def _hybrid_overlay_generator(_mode, _values, _mesh_override, _point_budget, _cancel_check, _is_preview):
    return _model_with_geometry(
        np.array([[0, 0, 0], [0.2, 0, 0], [0.2, 1, 0], [0.8, 0, 0], [1, 0, 0], [1, 1, 0]], dtype=np.float32),
        np.array([[0, 1, 2], [3, 4, 5]], dtype=np.int32),
        {
            "mode": "Hybrid",
            "axis": "X",
            "boundaries": [0.5],
            "structures": [{"color": "#E53935"}, {"color": "#1E88E5"}],
        },
    )


def _model() -> GeneratedModel:
    return _model_with_geometry(
        np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32),
        np.array([[0, 1, 2]], dtype=np.int32),
        None,
    )


def _model_with_geometry(vertices: np.ndarray, faces: np.ndarray, overlay_info: dict | None) -> GeneratedModel:
    return GeneratedModel(
        vertices=vertices,
        faces=faces,
        stats=MeshStats(30.0, 70.0, 0.1, 1.0),
        thickness_field=0.0,
        visualization_field=None,
        visualization_label="",
        title="sample",
        description="sample",
        profile={},
        grid_min=(0.0, 0.0, 0.0),
        grid_max=(1.0, 1.0, 1.0),
        grid_shape=(2, 2, 2),
        overlay_info=overlay_info,
    )


def _multiple_page_probe() -> MultiplePageMixin:
    page = MultiplePageMixin()
    app = _FakeMultipleApp()
    page.app = app
    app.page_builder = page
    return page


def _set_multiple_controls(page: MultiplePageMixin, name: str, structure: str, density: str, cell: str, mesh: str) -> None:
    page.app.inputs["Multiple_name"].setText(name)
    page.app.inputs["Multiple_structure"].setCurrentText(structure)
    page.app.inputs["Multiple_density"].setText(density)
    page.app.inputs["Multiple_cell"].setText(cell)
    page.app.inputs["Multiple_mesh"].setText(mesh)


def _multiple_control_values(page: MultiplePageMixin) -> tuple[str, str, str, str, str]:
    return (
        page.app.inputs["Multiple_name"].text(),
        page.app.inputs["Multiple_structure"].currentText(),
        page.app.inputs["Multiple_density"].text(),
        page.app.inputs["Multiple_cell"].text(),
        page.app.inputs["Multiple_mesh"].text(),
    )


def _sample_geometry(sample: dict) -> tuple:
    return (
        sample.get("density"),
        sample.get("cell"),
        sample.get("length"),
        sample.get("width"),
        sample.get("height"),
        sample.get(MULTIPLE_SAMPLE_MESH_KEY),
    )


def _deleted_checkbox(checked: bool) -> QCheckBox:
    checkbox = QCheckBox()
    checkbox.setChecked(checked)
    shiboken6.delete(checkbox)
    return checkbox


class _FakeMultipleApp:
    def __init__(self) -> None:
        self.sync_sticky_mesh_calls = 0
        self.run_generator_calls = []
        self.current_mode = MULTIPLE_MODE
        self.multiple_selected_index = 0
        self.multiple_shared_geometry_enabled = False
        self.multiple_selection_highlight_enabled = True
        self.multiple_grid_x = 3
        self.multiple_grid_y = 1
        self.multiple_grid_z = 1
        self.multiple_samples = [_named_sample("S1"), _named_sample("S2") | {"structure": "Schwarz P", "mesh": 0.42}]
        self.inputs = {
            "Multiple_name": _FakeLineEdit("S1"),
            "Multiple_family": _FakeCombo("TPMS"),
            "Multiple_structure": _FakeCombo("Gyroid"),
            "Multiple_mesh": _FakeLineEdit("0.15"),
            "Multiple_density": _FakeLineEdit("30"),
            "Multiple_cell": _FakeLineEdit("1"),
            "Multiple_lx": _FakeLineEdit("1"),
            "Multiple_ly": _FakeLineEdit("1"),
            "Multiple_lz": _FakeLineEdit("1"),
            "Multiple_origin_x": _FakeLineEdit("0"),
            "Multiple_origin_y": _FakeLineEdit("0"),
            "Multiple_origin_z": _FakeLineEdit("0"),
            MULTIPLE_SPACING_INPUT_KEY: _FakeLineEdit("1"),
            "Multiple_seed_count": _FakeLineEdit("24"),
            "Multiple_random_seed": _FakeLineEdit("42"),
            "Multiple_smoothing_sigma": _FakeLineEdit("1.6"),
            MULTIPLE_SELECTION_HIGHLIGHT_INPUT_KEY: _FakeButton(),
        }
        self.input_meta = {}
        self.multiple_sample_buttons = []
        self.multiple_variant_buttons = {}
        self.multiple_variant_panels = {}
        self.current_model = None
        self.render_settings_calls = []

    def get_val(self, key: str) -> float:
        return float(self.inputs[key].text())

    def _sync_sticky_mesh_control(self) -> None:
        self.sync_sticky_mesh_calls += 1

    def run_generator(self, mode: str, preview: bool = False) -> None:
        self.run_generator_calls.append((mode, preview))

    def _collect_mode_values(self, mode: str) -> dict:
        return {"mode": mode}

    def apply_render_settings(self, reset_camera: bool) -> None:
        self.render_settings_calls.append(reset_camera)


class _MultipleGenerationProbe(MainWindowModeStateMixin, MainWindowModeValueMixin):
    def __init__(self) -> None:
        self.current_mode = MULTIPLE_MODE
        self.run_generator_calls = []
        self.page_builder = object()
        self.multiple_selected_index = 1
        self.multiple_grid_x = 2
        self.multiple_grid_y = 1
        self.multiple_grid_z = 1
        self.multiple_samples = [_named_sample("S1"), _named_sample("S2")]

    def run_generator(self, mode: str, preview: bool = False) -> None:
        values = self._collect_mode_values(mode)
        names = [sample[MULTIPLE_SAMPLE_NAME_KEY] for sample in values[MULTIPLE_SAMPLE_VALUES_KEY]]
        self.run_generator_calls.append((mode, names))

    def get_val(self, _key: str) -> float:
        return 1.0


class _LeftPanelMultipleSpacingProbe(LeftPanelStateMixin):
    def __init__(self) -> None:
        self.inputs = {}
        self.multiple_sample_spacing = 1.0

    def get_val(self, _key: str) -> float:
        raise AssertionError("Spacing widget should not be required.")


class _FakeMultipleViewportOwner:
    def __init__(self) -> None:
        overlay = {
            MULTIPLE_OVERLAY_MODE_KEY: MULTIPLE_OVERLAY_MODE,
            MULTIPLE_OVERLAY_REGIONS_KEY: [
                {"start": 0, "end": 3},
                {"start": 3, "end": 8},
            ],
        }
        self.current_model = type("Model", (), {"overlay_info": overlay})()
        self.current_region_mesh_actors = []
        self.interactor = _FakeViewportInteractor()
        self.page_builder = _FakeSampleSelector()
        self.plotter = type("Plotter", (), {"renderer": object()})()

    def is_multiple_viewport_selection_active(self) -> bool:
        return True

    def select_multiple_sample_from_viewport(self, index: int) -> None:
        self.page_builder._select_multiple_sample(index)


class _FakeSampleSelector:
    def __init__(self) -> None:
        self.selected_indices = []

    def _select_multiple_sample(self, index: int) -> None:
        self.selected_indices.append(index)


class _FakeViewportInteractor:
    def __init__(self) -> None:
        self.event_position = (10, 10)
        self.registered_events = []

    def AddObserver(self, event_name, _callback):
        self.registered_events.append(event_name)
        return len(self.registered_events)

    def RemoveObserver(self, _observer_id) -> None:
        return None

    def GetEventPosition(self):
        return self.event_position


class _FakePicker:
    def __init__(self, cell_id: int) -> None:
        self.cell_id = cell_id

    def Pick(self, _x, _y, _z, _renderer) -> None:
        return None

    def GetActor(self):
        return None

    def GetCellId(self) -> int:
        return self.cell_id


class _FakePv:
    @staticmethod
    def Color(value: str) -> "_FakePvColor":
        """Create the color adapter expected by selection highlighting."""
        return _FakePvColor(value)


class _FakePvColor:
    def __init__(self, value: str) -> None:
        self.int_rgb = tuple(int(value[index:index + 2], 16) for index in (1, 3, 5))


class _FakeLineEdit:
    def __init__(self, value: str) -> None:
        self._value = value
        self._properties = {}

    def setText(self, value: str) -> None:
        self._value = str(value)

    def text(self) -> str:
        return self._value

    def setProperty(self, key: str, value: object) -> None:
        self._properties[key] = value

    def property(self, key: str) -> object:
        return self._properties.get(key)


class _FakeCombo(_FakeLineEdit):
    def __init__(self, value: str) -> None:
        super().__init__(value)
        self._items = [value]

    def addItems(self, items: list[str]) -> None:
        self._items.extend(items)

    def blockSignals(self, _blocked: bool) -> None:
        return None

    def clear(self) -> None:
        self._items = []

    def count(self) -> int:
        return len(self._items)

    def currentText(self) -> str:
        return self._value

    def itemText(self, index: int) -> str:
        return self._items[index]

    def setCurrentText(self, value: str) -> None:
        self._value = str(value)


class _FakeSpin:
    def __init__(self, value: float) -> None:
        self._value = float(value)

    def value(self) -> float:
        return self._value


class _FakeEmbeddedVariant:
    def __init__(self, values: dict) -> None:
        self.values = dict(values)
        self.written = {}

    def snapshot_inputs(self) -> dict:
        return dict(self.values)

    def write_inputs(self, values: dict) -> None:
        self.values.update(values)
        self.written.update(values)


def _mutate_embedded_variant(variant: _FakeEmbeddedVariant, value: str, result: bool) -> bool:
    variant.values["hy_cell"] = value
    return result


def _hybrid_mode_inputs(name: str, count: int, density: str, method: str) -> dict:
    regions = [{"name": name, "family": "tpms", "tpms": "Gyroid", "density": density}]
    regions.extend({"name": f"{name}-{index}", "family": "tpms", "tpms": "Schwarz P", "density": density} for index in range(2, count + 1))
    return {
        MULTIPLE_EMBEDDED_SEQUENTIAL_STATE_KEY: {
            "region_count": count,
            "regions": regions,
            "merge_regions": [{"method_display": method}],
        },
    }


class _FakeSequentialBuilder:
    def __init__(self, app) -> None:
        self.app = app
        self.rebuilt_count = 0

    def _sequential_mode_state(self, _mode: str) -> dict:
        return {
            "count_input_attr": "hybrid_count_input",
            "structure_widgets_attr": "hybrid_region_widgets",
            "merge_widgets_attr": "hybrid_merge_widgets",
        }

    def _rebuild_sequential_regions(self, _mode: str, count: int) -> None:
        self.rebuilt_count = int(count)
        self.app.hybrid_count_input = _FakeLineEdit(str(count))
        self.app.hybrid_region_widgets = [_fake_hybrid_region() for _index in range(count)]
        self.app.hybrid_merge_widgets = [_fake_hybrid_merge() for _index in range(max(count - 1, 0))]

    def _refresh_sequential_ui(self, _mode: str) -> None:
        return None


class _FailingSequentialCaptureBuilder:
    def _capture_sequential_state(self, _mode: str):
        raise AssertionError("Gradient should not capture sequential state")

    def _is_fusion_mode(self, _mode: str) -> bool:
        return False


class _FailingSequentialRebuildBuilder:
    def __init__(self) -> None:
        self.rebuild_requested = False

    def _rebuild_sequential_regions(self, _mode: str, _count: int) -> None:
        self.rebuild_requested = True
        raise AssertionError("Gradient should not rebuild sequential state")

    def _is_fusion_mode(self, _mode: str) -> bool:
        return False


def _fake_hybrid_region() -> dict:
    return {
        "name": _FakeLineEdit(""),
        "family": _FakeCombo("TPMS"),
        "tpms": _FakeCombo("Gyroid"),
        "custom": _FakeButton(),
        "eq": _FakePlainText(),
        "density": _FakeLineEdit("30"),
        "cell": _FakeLineEdit("1"),
        "density_mode": _FakeButton(),
        "color_chip": _FakeColorChip(),
        "color_chip_style": lambda color: color,
    }


def _fake_hybrid_merge() -> dict:
    return {
        "method": _FakeDataCombo("Smoothstep"),
        "boundary_position": None,
        "interphase_enabled": None,
        "interphase_thickness": None,
        "interphase_family": None,
        "interphase_structure": None,
        "interphase_cell": None,
        "interphase_density": None,
        "param_widgets": {},
    }


class _FakePlainText:
    def __init__(self) -> None:
        self.value = ""

    def setPlainText(self, value: str) -> None:
        self.value = str(value)

    def toPlainText(self) -> str:
        return self.value


class _FakeColorChip:
    def __init__(self) -> None:
        self.properties = {}
        self.style = ""

    def setProperty(self, key: str, value: str) -> None:
        self.properties[key] = value

    def setStyleSheet(self, style: str) -> None:
        self.style = style


class _FakeDataCombo(_FakeCombo):
    def __init__(self, value: str) -> None:
        super().__init__(value)
        self._data = [value, NO_MERGE_DISPLAY_NAME]

    def currentData(self):
        return self._value

    def findData(self, value: str) -> int:
        return self._data.index(value) if value in self._data else -1

    def setCurrentIndex(self, index: int) -> None:
        self._value = self._data[index]


class _FakeButton:
    def __init__(self) -> None:
        self.checked = False
        self.style = ""

    def setChecked(self, checked: bool) -> None:
        self.checked = checked

    def isChecked(self) -> bool:
        return self.checked

    def setStyleSheet(self, style: str) -> None:
        self.style = style


class _FakePanel:
    def __init__(self) -> None:
        self.visible = False

    def setVisible(self, visible: bool) -> None:
        self.visible = visible


class _FakeTitleGroup:
    def __init__(self) -> None:
        self.title = ""

    def setTitle(self, title: str) -> None:
        self.title = title


class _FakeGroup:
    def __init__(self) -> None:
        self.checked = False
        self.visible = False

    def setChecked(self, checked: bool) -> None:
        self.checked = checked

    def isChecked(self) -> bool:
        return self.checked

    def setVisible(self, visible: bool) -> None:
        self.visible = visible


if __name__ == "__main__":
    unittest.main()
