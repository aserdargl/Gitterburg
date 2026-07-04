from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np

from core.analysis import MeshStats
from mode_catalog import MAIN_TABS, MODE_TITLES, NON_GENERATIVE_MODES, PLACEHOLDER_MODES, SUB_TABS
from services.model_entities import GeneratedModel
from services.model_service import GenerationCancelledError
from services.model_service_fields import current_generation_stage, set_generation_stage
from services.multiple_design_constants import (
    MULTIPLE_MAIN_TAB,
    MULTIPLE_GRID_X_KEY,
    MULTIPLE_GRID_Y_KEY,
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
    MULTIPLE_SAMPLE_SPACING_KEY,
    MULTIPLE_SAMPLE_SOLID_VOLUME_KEY,
    MULTIPLE_SAMPLE_SURFACE_AREA_KEY,
    MULTIPLE_SAMPLE_STRUCTURE_KEY,
    MULTIPLE_SAMPLE_MODE_VALUES_KEY,
    MULTIPLE_SAMPLE_VARIANT_KEY,
    MULTIPLE_SAMPLE_VALUES_KEY,
)
from services.multiple_design_model import generate_multiple_model
from services.multiple_sample_selection import multiple_sample_index_for_face
from services.multiple_viewport_selection import MultipleViewportSelectionController
from ui_components.main_window_mode_state_mixin import MainWindowModeStateMixin
from ui_components.multiple_page import MultiplePageMixin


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
        self.assertIn("MultiplePageMixin", source)
        self.assertIn("return self._create_multiple_page()", source)
        navigation = Path("ui_components/navigation.py").read_text(encoding="utf-8")
        self.assertIn("_refresh_multiple_tools_bar", navigation)

    def test_multiple_grid_tools_use_shared_compact_stepper(self) -> None:
        """Multiple toolbar X/Y controls must not return to the wide QSpinBox path."""
        source = Path("ui_components/multiple_page.py").read_text(encoding="utf-8")
        grid_block = source.split("def _add_grid_tool", 1)[1].split("def _add_multiple_toolbar_combo", 1)[0]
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
            '"Multiple_spacing", "Spacing Between"',
        )
        positions = [geometry_block.index(item) for item in expected_order]
        self.assertEqual(sorted(positions), positions)
        self.assertNotIn('"Multiple_lx"', sample_block)
        self.assertNotIn('"Multiple_spacing"', sample_block)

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
        self.assertIn('MULTIPLE_SAMPLE_VARIANTS = ("Gradient", "Hybrid", "Anisotropic", "Hierarchic")', constants)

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
        self.assertEqual("Schwarz P", calls[3][1]["tpms_secondary"])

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
        self.assertEqual({"cell_x": 2.2, "cell_y": 2.3, "cell_z": 2.4}, calls[0][1])

    def test_multiple_variant_selection_shows_only_selected_panel(self) -> None:
        """Variant buttons must reveal only the selected sample editor."""
        page = _multiple_page_probe()
        page.app.multiple_variant_buttons = {"Gradient": _FakeButton(), "Hybrid": _FakeButton()}
        page.app.multiple_variant_panels = {"Gradient": _FakePanel(), "Hybrid": _FakePanel()}
        page._set_multiple_variant("Hybrid")
        self.assertFalse(page.app.multiple_variant_panels["Gradient"].visible)
        self.assertTrue(page.app.multiple_variant_panels["Hybrid"].visible)

    def test_multiple_toolbar_does_not_restore_duplicate_or_clear(self) -> None:
        """Multiple controls must not restore removed Duplicate or Clear buttons."""
        source = Path("ui_components/multiple_page.py").read_text(encoding="utf-8")
        self.assertNotIn('"Duplicate"', source)
        self.assertNotIn('"Clear"', source)
        self.assertNotIn("_duplicate_multiple_sample", source)
        self.assertNotIn("_clear_selected_multiple_sample", source)

    def test_multiple_grid_values_update_grid_size_and_preview(self) -> None:
        """X/Y grid controls must resize samples without a separate apply button."""
        page = _multiple_page_probe()
        page.app.multiple_grid_x_spin = _FakeSpin(2)
        page.app.multiple_grid_y_spin = _FakeSpin(2)
        page._on_multiple_grid_value_changed()
        self.assertEqual(2, page.app.multiple_grid_x)
        self.assertEqual(2, page.app.multiple_grid_y)
        self.assertEqual(4, len(page.app.multiple_samples))
        self.assertEqual([(MULTIPLE_MODE, True)], page.app.run_generator_calls)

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

    def test_spacing_change_recomputes_automatic_multiple_origins(self) -> None:
        """Spacing edits must not leave the old default origin path active."""
        page = _multiple_page_probe()
        page.app.inputs["Multiple_spacing"].setText("0.25")
        page._prepare_multiple_samples_for_generation()
        self.assertEqual(1.25, page.app.multiple_samples[1][MULTIPLE_SAMPLE_ORIGIN_X_KEY])

    def test_multiple_generation_keeps_only_mesh_parts_before_assembly(self) -> None:
        """Multiple must not keep full GeneratedModel objects until final assembly."""
        source = Path("services/multiple_design_model.py").read_text(encoding="utf-8")
        self.assertIn("MultipleSamplePart", source)
        self.assertNotIn("models = [_generate_sample", source)
        self.assertNotIn("_assemble_multiple_model(models", source)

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

    def test_sticky_mesh_change_stores_selected_multiple_sample(self) -> None:
        """Sticky mesh edits must update the selected sample before Generate."""
        source = Path("ui_components/main_window_mode_state_mixin.py").read_text(encoding="utf-8")
        sticky_block = source.split("def _on_sticky_mesh_changed", 1)[1].split("def _style_sticky_cad_mesh_button", 1)[0]
        self.assertIn("if self.current_mode == MULTIPLE_MODE:", sticky_block)
        self.assertIn("self._store_current_multiple_sample()", sticky_block)

    def test_generate_all_applies_sticky_mesh_to_every_sample(self) -> None:
        """A.Generate must not keep using only the selected sample mesh."""
        app = _MultipleGenerateAllProbe()
        app.generate_all_current_mode()
        self.assertEqual([(MULTIPLE_MODE, False)], app.run_generator_calls)
        self.assertEqual([0.25, 0.25], [sample["mesh"] for sample in app.multiple_samples])
        self.assertEqual("0.25", app.inputs["Multiple_mesh"].text())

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


def _sample(family: str, structure: str, color: str = "#3A6DB5") -> dict:
    return {
        MULTIPLE_SAMPLE_FAMILY_KEY: family,
        MULTIPLE_SAMPLE_STRUCTURE_KEY: structure,
        MULTIPLE_SAMPLE_COLOR_KEY: color,
        "length": 1.0,
        "width": 1.0,
        "height": 1.0,
        "mesh": 0.5,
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


class _FakeMultipleApp:
    def __init__(self) -> None:
        self.sync_sticky_mesh_calls = 0
        self.run_generator_calls = []
        self.current_mode = MULTIPLE_MODE
        self.multiple_selected_index = 0
        self.multiple_grid_x = 3
        self.multiple_grid_y = 1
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
            "Multiple_spacing": _FakeLineEdit("1"),
            "Multiple_seed_count": _FakeLineEdit("24"),
            "Multiple_random_seed": _FakeLineEdit("42"),
            "Multiple_smoothing_sigma": _FakeLineEdit("1.6"),
        }
        self.input_meta = {}
        self.multiple_sample_buttons = []
        self.multiple_variant_buttons = {}
        self.multiple_variant_panels = {}

    def get_val(self, key: str) -> float:
        return float(self.inputs[key].text())

    def _sync_sticky_mesh_control(self) -> None:
        self.sync_sticky_mesh_calls += 1

    def run_generator(self, mode: str, preview: bool = False) -> None:
        self.run_generator_calls.append((mode, preview))


class _MultipleGenerateAllProbe(MainWindowModeStateMixin):
    def __init__(self) -> None:
        self.current_mode = MULTIPLE_MODE
        self.run_generator_calls = []
        self.sticky_mesh_input = _FakeSpin(0.25)
        self.sticky_mesh_unit_combo = _FakeCombo("mm")
        self.inputs = {"Multiple_mesh": _FakeLineEdit("0.15")}
        self.input_meta = {}
        self.multiple_samples = [_named_sample("S1"), _named_sample("S2")]

    def run_generator(self, mode: str, preview: bool = False) -> None:
        self.run_generator_calls.append((mode, preview))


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


class _FakeLineEdit:
    def __init__(self, value: str) -> None:
        self._value = value

    def setText(self, value: str) -> None:
        self._value = str(value)

    def text(self) -> str:
        return self._value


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


class _FakeButton:
    def __init__(self) -> None:
        self.checked = False
        self.style = ""

    def setChecked(self, checked: bool) -> None:
        self.checked = checked

    def setStyleSheet(self, style: str) -> None:
        self.style = style


class _FakePanel:
    def __init__(self) -> None:
        self.visible = False

    def setVisible(self, visible: bool) -> None:
        self.visible = visible


if __name__ == "__main__":
    unittest.main()
