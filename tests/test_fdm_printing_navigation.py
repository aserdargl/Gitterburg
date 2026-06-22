from __future__ import annotations

import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from core.analysis import MeshStats
from mode_catalog import MAIN_TABS, MODE_TITLES, PLACEHOLDER_MODES, SUB_TABS
from services.model_entities import GeneratedModel
from ui_components.main_window_mode_state_mixin import MainWindowModeStateMixin


ROOT = Path(__file__).resolve().parents[1]
FDM_PAGE_PATH = ROOT / "ui_components" / "fdm_printing_page.py"
MODE_STATE_PATH = ROOT / "ui_components" / "main_window_mode_state_mixin.py"


class FdmPrintingNavigationTest(unittest.TestCase):
    """Regression coverage for the dedicated 3D Printing / FDM area."""

    def test_3d_printing_tab_sits_after_texture(self) -> None:
        """3D Printing must be a main tab beside Texture."""
        tab_ids = [tab_id for tab_id, _label in MAIN_TABS]
        self.assertEqual("texture", tab_ids[tab_ids.index("printing") - 1])
        self.assertEqual("3D Printing", dict(MAIN_TABS)["printing"])

    def test_fdm_sub_tab_is_registered(self) -> None:
        """FDM must be the first 3D Printing sub tab."""
        self.assertEqual(["FDM"], SUB_TABS["printing"])
        self.assertEqual("FDM", MODE_TITLES["FDM"])
        self.assertIn("FDM", PLACEHOLDER_MODES)

    def test_fdm_page_contains_detailed_printing_groups(self) -> None:
        """The FDM page must expose the minimum meaningful FDM profile."""
        source = FDM_PAGE_PATH.read_text(encoding="utf-8")
        for label in [
            "Target Model",
            "Import G-Code",
            "Solidify Layers",
            "Apply",
            "Printing Parameters",
            "Nozzle Diameter",
            "Mesh Size",
            "Actions",
            "Export STL",
        ]:
            self.assertIn(label, source)
        for removed_group in ["Layer Slicing", "Mesh Settings"]:
            self.assertNotIn(removed_group, source)
        for removed in ["Complete Solid", "Wall / Perimeter Count", "Infill", "Wall Lines", "Print Speed", "Temperature"]:
            self.assertNotIn(removed, source)

    def test_fdm_page_hides_generation_action_bar(self) -> None:
        """FDM settings must not expose the geometry Generate bar."""
        source = MODE_STATE_PATH.read_text(encoding="utf-8")
        self.assertIn('if self.current_mode == "FDM":', source)
        self.assertIn('hidden = self.current_mode == "FDM"', source)
        self.assertIn("self.sticky_actions_group.setVisible(not hidden)", source)

    def test_fdm_page_keeps_upper_content_compact_above_actions(self) -> None:
        """FDM upper labels must not expand and recreate the top whitespace."""
        source = FDM_PAGE_PATH.read_text(encoding="utf-8")
        stretch_index = source.index("layout.addStretch(FDM_ACTIONS_TOP_STRETCH)")
        actions_index = source.index("layout.addWidget(self._create_fdm_actions_group())")

        self.assertLess(stretch_index, actions_index)
        self.assertIn("def _keep_fdm_widget_compact", source)
        self.assertIn("self._keep_fdm_widget_compact(title)", source)
        self.assertIn("self._keep_fdm_widget_compact(subtitle)", source)
        self.assertIn("QSizePolicy.Policy.Fixed", source)

    def test_send_3d_button_path_is_removed(self) -> None:
        """Mode pages must not expose the old Send 3D path."""
        mode_source = MODE_STATE_PATH.read_text(encoding="utf-8")
        self.assertFalse((ROOT / "ui_components" / "fdm_printing_panel.py").exists())
        self.assertNotIn("send_current_model_to_3d_printing", mode_source)
        self.assertNotIn('"Send 3D"', mode_source)

    def test_fdm_apply_button_uses_target_profile_path(self) -> None:
        """FDM Apply must store selected settings on the printing target path."""
        page_source = FDM_PAGE_PATH.read_text(encoding="utf-8")
        mode_source = MODE_STATE_PATH.read_text(encoding="utf-8")
        self.assertIn('"Apply"', page_source)
        self.assertIn('"Import G-Code"', page_source)
        self.assertIn('"Solidify Layers"', page_source)
        self.assertIn('"Export STL"', page_source)
        self.assertNotIn('"Complete Solid"', page_source)
        self.assertIn("save_current_stl", page_source)
        self.assertIn("apply_fdm_printing_settings", page_source)
        self.assertIn("import_gcode_for_fdm", page_source)
        self.assertIn("solidify_gcode_layers_for_fdm", page_source)
        self.assertNotIn("complete_solidify_gcode_layers_for_fdm", page_source)
        self.assertIn("def apply_fdm_printing_settings", mode_source)
        self.assertIn("def import_gcode_for_fdm", mode_source)
        self.assertIn("def solidify_gcode_layers_for_fdm", mode_source)
        self.assertNotIn("def complete_solidify_gcode_layers_for_fdm", mode_source)
        self.assertIn("import_gcode_as_fdm_model", mode_source)
        self.assertIn("solidify_gcode_layers", mode_source)
        self.assertNotIn("complete_solidify_gcode_layers", mode_source)
        self.assertIn("printing_target_fdm_profile", mode_source)
        self.assertIn("_collect_fdm_printing_profile", mode_source)
        self.assertIn("apply_fdm_surface_effect", mode_source)
        self.assertIn('self._render_current_model("FDM", preview=True)', mode_source)
        self.assertIn("_begin_fdm_apply_feedback", mode_source)
        self.assertIn("_finish_fdm_apply_feedback", mode_source)

    def test_fdm_apply_creates_surface_layer_geometry(self) -> None:
        """FDM Apply must create FDM surface-layer geometry without changing target."""
        window = _FdmApplyWindow()
        original_vertices = window.printing_target_model.vertices.copy()

        self.assertTrue(window.apply_fdm_printing_settings())

        np.testing.assert_allclose(original_vertices, window.printing_target_model.vertices, atol=1e-6)
        self.assertFalse(np.allclose(original_vertices, window.current_model.vertices, atol=1e-6))
        self.assertEqual(("FDM", True), window.render_call)
        self.assertIn("fdm_printing", window.current_model.profile)
        self.assertIn("fdm_layer_metrics", window.current_model.profile)
        profile = window.current_model.profile["fdm_printing"]
        self.assertEqual(0.4, profile["nozzle_diameter"])
        self.assertNotIn("wall_perimeter_count", profile)
        self.assertNotIn("infill_density", profile)
        self.assertNotIn("infill_pattern", profile)
        self.assertGreater(window.current_model.profile["fdm_layer_metrics"]["layer_count"], 0)
        self.assertGreater(window.current_model.profile["fdm_layer_metrics"]["max_xy_shift"], 0.0)
        self.assertIn("nozzle 0.4 mm", window.status_text)
        self.assertNotIn("walls", window.status_text)
        self.assertNotIn("infill", window.status_text)
        self.assertIn("layer 0.2 mm", window.summary_text)
        self.assertIn("nozzle 0.4 mm", window.summary_text)
        self.assertEqual(100, window.spinner.value)
        self.assertTrue(window.spinner.visible)

    def test_fdm_apply_uses_current_model_when_target_state_is_missing(self) -> None:
        """FDM Apply must not reject a sent/current model when target state is missing."""
        window = _FdmApplyWindow()
        window.current_model = window.printing_target_model
        window.printing_target_model = None

        self.assertTrue(window.apply_fdm_printing_settings())

        self.assertIsNotNone(window.printing_target_model)
        self.assertIn("FDM surface layers applied", window.status_text)

    def test_repeated_fdm_apply_uses_original_target_model(self) -> None:
        """Repeated Apply must keep using the original target model."""
        window = _FdmApplyWindow()
        original = window.printing_target_model
        original_vertices = original.vertices.copy()

        window.apply_fdm_printing_settings()
        window.inputs["printing_fdm_layer_thickness"] = _Text("0.3")
        window.apply_fdm_printing_settings()

        self.assertIs(window.printing_target_model, original)
        np.testing.assert_allclose(original_vertices, window.printing_target_model.vertices, atol=1e-6)
        self.assertFalse(np.allclose(original_vertices, window.current_model.vertices, atol=1e-6))

    def test_repeated_fdm_apply_updates_nozzle_geometry(self) -> None:
        """Changing nozzle diameter and applying again must update visible geometry."""
        window = _FdmApplyWindow()

        window.inputs["printing_fdm_nozzle_diameter"] = _Text("0.2")
        window.apply_fdm_printing_settings()
        narrow_vertices = window.current_model.vertices.copy()
        narrow_shift = window.current_model.profile["fdm_layer_metrics"]["max_xy_shift"]

        window.inputs["printing_fdm_nozzle_diameter"] = _Text("0.8")
        window.apply_fdm_printing_settings()

        self.assertFalse(np.allclose(narrow_vertices, window.current_model.vertices, atol=1e-6))
        self.assertGreater(window.current_model.profile["fdm_layer_metrics"]["max_xy_shift"], narrow_shift)

    def test_gcode_import_auto_shows_solidify_result(self) -> None:
        """Imported G-code must immediately run the Solidify Layers path."""
        window = _FdmApplyWindow()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "closed.gcode"
            path.write_text(_closed_square_gcode(), encoding="utf-8")

            self.assertTrue(window._import_gcode_for_fdm_path(str(path)))

        self.assertGreater(window.current_model.vertices.shape[0], 0)
        self.assertGreater(window.current_model.faces.shape[0], 0)
        self.assertIn("gcode_layer_solid", window.current_model.profile)
        self.assertEqual(str(path), window.printing_gcode_source_path)
        self.assertIn("G-code layers solidified", window.status_text)
        self.assertEqual(("FDM", True), window.render_call)

    def test_gcode_import_updates_parameter_inputs_from_metadata(self) -> None:
        """Imported G-code metadata must update visible FDM parameter inputs."""
        window = _FdmApplyWindow()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "metadata.gcode"
            path.write_text(_metadata_gcode(), encoding="utf-8")

            self.assertTrue(window._import_gcode_for_fdm_path(str(path)))

        self.assertEqual("0.16", window.inputs["printing_fdm_layer_thickness"].text())
        self.assertEqual("0.6", window.inputs["printing_fdm_nozzle_diameter"].text())

    def test_gcode_solidify_sets_current_model_for_stl_export(self) -> None:
        """Solidified G-code layers must become the current STL-ready mesh."""
        window = _FdmApplyWindow()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "closed.gcode"
            path.write_text(_closed_square_gcode(), encoding="utf-8")
            self.assertTrue(window._import_gcode_for_fdm_path(str(path)))

        self.assertGreater(window.current_model.vertices.shape[0], 0)
        self.assertGreater(window.current_model.faces.shape[0], 0)
        self.assertIn("gcode_layer_solid", window.current_model.profile)
        self.assertIn("G-code layers solidified", window.status_text)

    def test_gcode_solidify_falls_back_to_visible_toolpath(self) -> None:
        """Solidify must show nozzle paths when strict closed contours are missing."""
        window = _FdmApplyWindow()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "open-path.gcode"
            path.write_text(_open_path_gcode(), encoding="utf-8")
            self.assertTrue(window._import_gcode_for_fdm_path(str(path)))

        self.assertGreater(window.current_model.vertices.shape[0], 0)
        self.assertGreater(window.current_model.faces.shape[0], 0)
        self.assertIn("gcode_fdm", window.current_model.profile)
        self.assertIn("No closed contours found", window.status_text)


class _FdmApplyWindow(MainWindowModeStateMixin):
    def __init__(self) -> None:
        self.inputs = {
            "printing_fdm_layer_thickness": _Text("0.2"),
            "printing_fdm_nozzle_diameter": _Text("0.4"),
            "printing_fdm_mesh_size": _Text("0.5"),
        }
        self.mode_titles = {"FDM": "FDM", "Normal": "Normal"}
        self.status = SimpleNamespace(setText=lambda text: setattr(self, "status_text", text))
        self.printing_target_summary_label = SimpleNamespace(setText=lambda text: setattr(self, "summary_text", text))
        self.spinner = _Spinner()
        self.printing_target_model = _model()
        self.current_model = None
        self.printing_target_source_mode = "Normal"
        self.render_call = None

    def _render_current_model(self, mode: str, preview: bool) -> None:
        self.render_call = (mode, preview)


class _Toggle:
    def __init__(self, checked: bool) -> None:
        self._checked = checked

    def isChecked(self) -> bool:
        return self._checked


class _Text:
    def __init__(self, text: str) -> None:
        self._text = text

    def text(self) -> str:
        return self._text

    def setText(self, text: str) -> None:
        self._text = text


class _Spinner:
    def __init__(self) -> None:
        self.value = None
        self.visible = False

    def setValue(self, value: int) -> None:
        self.value = value

    def show(self) -> None:
        self.visible = True

    def hide(self) -> None:
        self.visible = False


def _model() -> GeneratedModel:
    return GeneratedModel(
        vertices=np.asarray([[0.0, 0.0, 0.05], [1.0, 0.0, 0.21], [0.0, 1.0, 0.49]], dtype=np.float32),
        faces=np.asarray([[0, 1, 2]], dtype=np.int32),
        stats=MeshStats(0.0, 0.0, 0.0, 0.0),
        thickness_field=0.0,
        visualization_field=None,
        visualization_label="",
        title="Test Model",
        description="Test",
        profile={},
        grid_min=(0.0, 0.0, 0.0),
        grid_max=(1.0, 1.0, 1.0),
        grid_shape=(1, 1, 1),
    )


def _sample_gcode() -> str:
    return "\n".join(
        [
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.2",
            "G1 X10 Y0 E0.5",
            "G1 X10 Y10",
            "G1 X10 Y10 Z0.4",
            "G1 X0 Y10 E1.0",
        ]
    )


def _metadata_gcode() -> str:
    return "\n".join(
        [
            "; layer_height = 0.16",
            "; nozzle_diameter = 0.6",
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.16",
            "G1 X10 Y0 E0.5",
        ]
    )


def _closed_square_gcode() -> str:
    return "\n".join(
        [
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.2",
            "G1 X10 Y0 E0.2",
            "G1 X10 Y10 E0.4",
            "G1 X0 Y10 E0.6",
            "G1 X0 Y0 E0.8",
        ]
    )


def _open_square_gcode() -> str:
    return "\n".join(
        [
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.2",
            "G1 X10 Y0 E0.2",
            "G1 X10 Y10 E0.4",
            "G1 X0 Y10 E0.6",
        ]
    )


def _open_path_gcode() -> str:
    return "\n".join(
        [
            "G90",
            "M82",
            "G92 E0",
            "G1 X0 Y0 Z0.2",
            "G1 X10 Y0 E0.5",
        ]
    )


if __name__ == "__main__":
    unittest.main()
