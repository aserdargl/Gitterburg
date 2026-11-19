from __future__ import annotations

from source_behavior_fixtures import select_mode

import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from constants import MESH_AUTO_TARGET_POINTS
from core.analysis import MeshStats
from mode_catalog import (
    MAIN_TABS,
    MODE_TITLES,
    NON_GENERATIVE_MODES,
    PLACEHOLDER_MODES,
    SUB_TABS,
)
from services.model_entities import GeneratedModel
from ui_components.main_window_mode_state_mixin import MainWindowModeStateMixin


ROOT = Path(__file__).resolve().parents[1]
FDM_PAGE_PATH = ROOT / "modules" / "printing" / "pages.py"
MODE_STATE_PATH = ROOT / "ui_components" / "main_window_mode_state_mixin.py"


import pytest
from source_behavior_fixtures import behavior_window  # noqa: F401


class FdmPrintingNavigationTest(unittest.TestCase):
    """Regression coverage for the dedicated 3D Printing / FDM area."""

    @pytest.fixture(autouse=True)
    def _behavior_host(self, window):
        self.window = window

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
        self.assertIn("FDM", NON_GENERATIVE_MODES)

    def test_fdm_page_contains_detailed_printing_groups(self):
        from PySide6.QtWidgets import QLabel, QPushButton, QGroupBox

        w = self.window
        select_mode(w, "printing", "FDM")
        page = w.stacked_widget.currentWidget()
        texts = (
            [x.text() for x in page.findChildren(QLabel)]
            + [x.text() for x in page.findChildren(QPushButton)]
            + [
                x.title().removeprefix("v  ").removeprefix(">  ")
                for x in page.findChildren(QGroupBox)
            ]
        )
        texts += [b.text() for b in w.fdm_actions_group.findChildren(QPushButton)]
        texts.append(w.printing_generate_button.text())
        for text in (
            "Target Model",
            "Import",
            "Generate",
            "Printing Parameters",
            "Nozzle Diameter",
            "Mesh Size",
            "Auto Mesh",
            "Export",
            "Stop",
        ):
            self.assertIn(text, texts)
        for text in (
            "Layer Slicing",
            "Mesh Settings",
            "Apply",
            "Export STL",
            "Solidify Layers",
            "Complete Solid",
            "Wall / Perimeter Count",
            "Infill",
            "Wall Lines",
            "Print Speed",
            "Temperature",
        ):
            self.assertNotIn(text, texts)

    def test_fdm_page_hides_generation_action_bar(self):
        w = self.window
        select_mode(w, "printing", "FDM")
        self.assertTrue(w.sticky_actions_group.isHidden())
        select_mode(w, "lattice", "Normal")
        self.assertFalse(w.sticky_actions_group.isHidden())

    def test_fdm_page_keeps_upper_content_compact_above_actions(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QApplication, QSizePolicy
        from source_behavior_fixtures import containing_layout

        w = self.window
        select_mode(w, "printing", "FDM")
        page = w.stacked_widget.currentWidget()
        layout = page.widget().layout()
        self.assertEqual(
            QSizePolicy.Policy.Expanding, page.sizePolicy().verticalPolicy()
        )
        for key in ("title", "subtitle"):
            self.assertEqual(
                QSizePolicy.Policy.Fixed,
                w.page_meta["FDM"][key].sizePolicy().verticalPolicy(),
            )
        self.assertTrue(layout.itemAt(layout.count() - 1).spacerItem())
        meta = w.page_meta["FDM"]
        sections = meta["inspector_sections"]
        controls = (meta["title"], sections["target"], sections["parameters"])
        original_size = w.size()
        try:
            for width, height in ((1360, 880), (1120, 700)):
                with self.subTest(width=width, height=height):
                    w.resize(width, height)
                    QApplication.processEvents()
                    for widget in controls:
                        self.assertIsNotNone(containing_layout(layout, widget))
                        self.assertTrue(widget.isVisibleTo(page.widget()))
                    for above, below in zip(controls, controls[1:]):
                        bottom = above.mapTo(page.widget(), QPoint(0, above.height())).y()
                        top = below.mapTo(page.widget(), QPoint()).y()
                        self.assertLessEqual(bottom, top)
        finally:
            w.resize(original_size)
            QApplication.processEvents()
        command = w.feature_workbench.command_bar.layout()
        self.assertEqual(command.indexOf(w.generation_actions_group) + 1, command.indexOf(w.fdm_actions_group))

    def test_fdm_sticky_hide_does_not_force_old_blank_page_height(self):
        w = self.window
        select_mode(w, "printing", "FDM")
        self.assertTrue(w.sticky_actions_group.isHidden())
        self.assertLess(
            w.stacked_widget.currentWidget().minimumHeight(), w.stacked_widget.height()
        )

    def test_fdm_actions_are_not_wrapped_in_inner_group(self):
        from PySide6.QtWidgets import QWidget, QGroupBox

        w = self.window
        select_mode(w, "printing", "FDM")
        self.assertIs(type(w.fdm_actions_group), QWidget)
        self.assertEqual([], w.fdm_actions_group.findChildren(QGroupBox))

    def test_fdm_actions_match_sticky_button_row(self):
        from PySide6.QtWidgets import QHBoxLayout
        from ui_components.command_bar_constants import COMMAND_BUTTON_HEIGHT

        w = self.window
        select_mode(w, "printing", "FDM")
        layout = w.fdm_actions_group.layout()
        self.assertIsInstance(layout, QHBoxLayout)
        self.assertIs(w.printing_generate_button, w.sticky_generate_btn)
        self.assertTrue(w.printing_stop_button.isHidden())
        self.assertTrue(w.printing_export_stl_button.isHidden())
        self.assertIs(layout.itemAt(1).widget(), w.inputs["printing_fdm_mesh_size"])
        self.assertEqual(COMMAND_BUTTON_HEIGHT, w.printing_generate_button.height())

    def test_fdm_import_uses_the_shared_header_trailing_slot(self):
        w = self.window
        select_mode(w, "printing", "FDM")
        title = w.page_meta["FDM"]["title"]
        button = w.printing_import_gcode_button
        self.assertIs(title.parentWidget(), button.parentWidget())
        from source_behavior_fixtures import containing_layout

        layout = containing_layout(title.parentWidget().layout(), title)
        self.assertGreater(layout.indexOf(button), layout.indexOf(title))

    def test_send_3d_button_path_is_removed(self):
        self.assertFalse((ROOT / "ui_components" / "fdm_printing_panel.py").exists())
        from PySide6.QtWidgets import QPushButton

        w = self.window
        self.assertFalse(hasattr(w, "send_current_model_to_3d_printing"))
        self.assertNotIn("Send 3D", [b.text() for b in w.findChildren(QPushButton)])

    def test_fdm_apply_button_uses_target_profile_path(self):
        from unittest.mock import Mock
        from ui_components.fdm_printing_page import FdmPrintingPageMixin
        from PySide6.QtWidgets import QPushButton

        from unittest.mock import patch
        w = self.window
        select_mode(w, "printing", "FDM")
        for button, method in ((w.printing_generate_button, "apply_fdm_printing_settings"),
                               (w.sticky_output_btn, "save_current_surface_mesh"),
                               (w.printing_stop_button, "stop_fdm_printing_operation"),
                               (w.printing_import_gcode_button, "import_gcode_for_fdm")):
            if button in (w.printing_stop_button, w.printing_import_gcode_button):
                continue  # Their existing bound Qt callbacks are covered by the page tests.
            with patch.object(w, method) as callback:
                if button is w.sticky_output_btn:
                    next(a for a in button.menu().actions() if a.text() == "Surface").trigger()
                else:
                    button.click()
                callback.assert_called_once()

    def test_fdm_apply_creates_surface_layer_geometry(self) -> None:
        """FDM Apply must create FDM surface-layer geometry without changing target."""
        window = _FdmApplyWindow()
        original_vertices = window.printing_target_model.vertices.copy()

        self.assertTrue(window.apply_fdm_printing_settings())

        np.testing.assert_allclose(
            original_vertices, window.printing_target_model.vertices, atol=1e-6
        )
        self.assertGreater(len(window.current_model.faces), len(window.printing_target_model.faces))
        self.assertEqual(("FDM", False), window.render_call)
        self.assertFalse(window.current_model_is_visual_preview)
        self.assertIn("fdm_printing", window.current_model.profile)
        self.assertIn("fdm_layer_metrics", window.current_model.profile)
        profile = window.current_model.profile["fdm_printing"]
        self.assertEqual(0.4, profile["nozzle_diameter"])
        self.assertNotIn("wall_perimeter_count", profile)
        self.assertNotIn("infill_density", profile)
        self.assertNotIn("infill_pattern", profile)
        self.assertGreater(
            window.current_model.profile["fdm_layer_metrics"]["layer_count"], 0
        )
        self.assertGreater(
            window.current_model.profile["fdm_layer_metrics"]["max_xy_shift"], 0.0
        )
        self.assertIn("nozzle 0.4 mm", window.status_text)
        self.assertNotIn("walls", window.status_text)
        self.assertNotIn("infill", window.status_text)
        self.assertIn("layer 0.2 mm", window.summary_text)
        self.assertIn("nozzle 0.4 mm", window.summary_text)
        self.assertEqual(100, window.spinner.value)
        self.assertTrue(window.spinner.visible)

    def test_fdm_auto_mesh_overrides_manual_mesh_size(self) -> None:
        """FDM Auto Mesh must not keep using the stale manual mesh size."""
        window = _FdmApplyWindow()
        window.input_meta["printing_fdm_mesh_size"]["auto"] = _Toggle(True)

        self.assertTrue(window.apply_fdm_printing_settings())

        profile = window.current_model.profile["fdm_printing"]
        self.assertNotEqual(0.5, profile["mesh_size"])
        self.assertAlmostEqual(
            (1.0 / MESH_AUTO_TARGET_POINTS) ** (1.0 / 3.0), profile["mesh_size"]
        )
        self.assertEqual(
            f"{profile['mesh_size']:.4g}",
            window.inputs["printing_fdm_mesh_size"].text(),
        )

    def test_fdm_stop_preserves_current_model(self) -> None:
        """FDM Stop must cancel work without clearing the current model."""
        window = _FdmApplyWindow()
        window.current_model = window.printing_target_model

        window.stop_fdm_printing_operation()

        self.assertIs(window.printing_target_model, window.current_model)
        self.assertFalse(window.clear_called)
        self.assertIn("FDM operation stopped", window.status_text)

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
        first_result = window.current_model.vertices.copy()
        window.inputs["printing_fdm_layer_thickness"] = _Text("0.3")
        window.apply_fdm_printing_settings()

        self.assertIs(window.printing_target_model, original)
        np.testing.assert_allclose(
            original_vertices, window.printing_target_model.vertices, atol=1e-6
        )
        self.assertFalse(
            np.allclose(first_result, window.current_model.vertices, atol=1e-6)
        )

    def test_repeated_fdm_apply_updates_nozzle_geometry(self) -> None:
        """Changing nozzle diameter and applying again must update visible geometry."""
        window = _FdmApplyWindow()

        window.inputs["printing_fdm_nozzle_diameter"] = _Text("0.2")
        window.apply_fdm_printing_settings()
        narrow_vertices = window.current_model.vertices.copy()
        narrow_shift = window.current_model.profile["fdm_layer_metrics"]["max_xy_shift"]

        window.inputs["printing_fdm_nozzle_diameter"] = _Text("0.8")
        window.apply_fdm_printing_settings()

        self.assertFalse(
            np.allclose(narrow_vertices, window.current_model.vertices, atol=1e-6)
        )
        self.assertGreater(
            window.current_model.profile["fdm_layer_metrics"]["max_xy_shift"],
            narrow_shift,
        )

    def test_gcode_import_auto_shows_solid_mesh_result(self) -> None:
        """Imported G-code must immediately generate the solid mesh path."""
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
        self.assertEqual(("FDM", False), window.render_call)

    def test_gcode_import_auto_mesh_uses_imported_model_size(self) -> None:
        """G-code Auto Mesh must use imported path bounds before solidifying."""
        window = _FdmApplyWindow()
        window.input_meta["printing_fdm_mesh_size"]["auto"] = _Toggle(True)
        fallback = (1.0 / MESH_AUTO_TARGET_POINTS) ** (1.0 / 3.0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "closed.gcode"
            path.write_text(_closed_square_gcode(), encoding="utf-8")

            self.assertTrue(window._import_gcode_for_fdm_path(str(path)))

        profile = window.current_model.profile["fdm_printing"]
        self.assertNotEqual(0.5, profile["mesh_size"])
        self.assertGreater(profile["mesh_size"], fallback)
        self.assertEqual(
            f"{profile['mesh_size']:.4g}",
            window.inputs["printing_fdm_mesh_size"].text(),
        )

    def test_fdm_auto_mesh_off_preserves_visible_manual_mesh_size(self) -> None:
        """Manual Mesh Size must stay visible when Auto Mesh is off."""
        window = _FdmApplyWindow()
        window.input_meta["printing_fdm_mesh_size"]["auto"] = _Toggle(False)

        self.assertTrue(window.apply_fdm_printing_settings())

        self.assertEqual("0.5", window.inputs["printing_fdm_mesh_size"].text())

    def test_manual_mesh_size_changes_generated_surface_density(self) -> None:
        window = _FdmApplyWindow()
        mesh_size = window.inputs["printing_fdm_mesh_size"]

        mesh_size.setText("1.0")
        self.assertTrue(window.apply_fdm_printing_settings())
        coarse_faces = len(window.current_model.faces)
        mesh_size.setText("0.2")
        self.assertTrue(window.apply_fdm_printing_settings())

        self.assertGreater(len(window.current_model.faces), coarse_faces)

    def test_gcode_apply_resolidifies_without_manual_button(self) -> None:
        """Apply must re-solidify imported G-code after removing the manual button."""
        window = _FdmApplyWindow()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "closed.gcode"
            path.write_text(_closed_square_gcode(), encoding="utf-8")
            self.assertTrue(window._import_gcode_for_fdm_path(str(path)))

            window.inputs["printing_fdm_mesh_size"] = _Text("2.0")

            self.assertTrue(window.apply_fdm_printing_settings())
        profile = window.current_model.profile["fdm_printing"]
        self.assertEqual(2.0, profile["mesh_size"])

    def test_gcode_import_updates_parameter_inputs_from_metadata(self) -> None:
        """Imported G-code metadata must update visible FDM parameter inputs."""
        window = _FdmApplyWindow()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "metadata.gcode"
            path.write_text(_metadata_gcode(), encoding="utf-8")

            self.assertTrue(window._import_gcode_for_fdm_path(str(path)))

        self.assertEqual("0.16", window.inputs["printing_fdm_layer_thickness"].text())
        self.assertEqual("0.6", window.inputs["printing_fdm_nozzle_diameter"].text())

    def test_gcode_metadata_locks_inputs_and_shows_override_button(self) -> None:
        """Metadata-supplied params must lock the input and reveal the Edit button."""
        window = _FdmApplyWindow()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "metadata.gcode"
            path.write_text(_metadata_gcode(), encoding="utf-8")

            self.assertTrue(window._import_gcode_for_fdm_path(str(path)))

        self.assertTrue(window.inputs["printing_fdm_layer_thickness"].read_only)
        self.assertTrue(window.inputs["printing_fdm_nozzle_diameter"].read_only)
        self.assertTrue(
            window.input_meta["printing_fdm_layer_thickness"]["override"].visible
        )
        self.assertTrue(
            window.input_meta["printing_fdm_nozzle_diameter"]["override"].visible
        )

    def test_override_button_reactivates_locked_input(self) -> None:
        """Clicking the Edit override must unlock the input and hide the button."""
        window = _FdmApplyWindow()
        window._set_fdm_field_locked("layer_thickness", True)

        window._on_fdm_override_clicked("layer_thickness")

        self.assertFalse(window.inputs["printing_fdm_layer_thickness"].read_only)
        self.assertFalse(
            window.input_meta["printing_fdm_layer_thickness"]["override"].visible
        )
        self.assertTrue(window.inputs["printing_fdm_layer_thickness"].focused)

    def test_gcode_without_metadata_keeps_inputs_editable(self) -> None:
        """G-code lacking metadata must leave inputs editable with no override button."""
        window = _FdmApplyWindow()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "closed.gcode"
            path.write_text(_closed_square_gcode(), encoding="utf-8")

            self.assertTrue(window._import_gcode_for_fdm_path(str(path)))

        self.assertFalse(window.inputs["printing_fdm_layer_thickness"].read_only)
        self.assertFalse(
            window.input_meta["printing_fdm_nozzle_diameter"]["override"].visible
        )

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
        self.status = SimpleNamespace(
            setText=lambda text: setattr(self, "status_text", text)
        )
        self.printing_target_summary_label = SimpleNamespace(
            setText=lambda text: setattr(self, "summary_text", text)
        )
        self.spinner = _Spinner()
        self.input_meta = {
            "printing_fdm_mesh_size": {"auto": _Toggle(False)},
            "printing_fdm_layer_thickness": {"override": _Button()},
            "printing_fdm_nozzle_diameter": {"override": _Button()},
        }
        self.printing_target_model = _model()
        self.current_model = None
        self.printing_target_source_mode = "Normal"
        self.render_call = None
        self.clear_called = False

    def _render_current_model(self, mode: str, preview: bool) -> None:
        self.render_call = (mode, preview)

    def _start_background_task(
        self, _task_id, _status, task, on_success, on_failure, **_kwargs
    ) -> bool:
        """Run worker payloads immediately in this focused unit-test host."""
        try:
            on_success(task())
        except Exception as error:
            on_failure(str(error))
        return True

    def cancel_active_generation(self) -> bool:
        return False

    def stop_active_operations(self) -> bool:
        return self.cancel_active_generation()

    def clear_current_model(self) -> None:
        self.clear_called = True
        self.current_model = None


class _Toggle:
    def __init__(self, checked: bool) -> None:
        self._checked = checked

    def isChecked(self) -> bool:
        return self._checked


class _Text:
    def __init__(self, text: str) -> None:
        self._text = text
        self.read_only = False
        self.focused = False

    def text(self) -> str:
        return self._text

    def setText(self, text: str) -> None:
        self._text = text

    def setReadOnly(self, value: bool) -> None:
        self.read_only = value

    def setFocus(self) -> None:
        self.focused = True


class _Button:
    def __init__(self) -> None:
        self.visible = False

    def setVisible(self, value: bool) -> None:
        self.visible = value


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
        vertices=np.asarray(
            [[0.0, 0.0, 0.05], [1.0, 0.0, 0.21], [0.0, 1.0, 0.49]], dtype=np.float32
        ),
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
