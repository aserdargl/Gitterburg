"""Exercise real Texture controls, persistence, geometry history and rendering."""

import json
import time
from pathlib import Path

import numpy as np
import pyvista as pv
import pytest
import trimesh
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


def _settle_tasks(window):
    deadline = time.monotonic() + 30
    while window._background_tasks and time.monotonic() < deadline:
        QTest.qWait(20)
    assert not window._background_tasks
    QApplication.processEvents()


@pytest.mark.parametrize("mode", ["Texture Studio", "Pattern"])
def test_real_coating_apply_undo_edit_and_input_reload(tmp_path, monkeypatch, mode):
    from application_composition import build_default_main_window_dependencies
    from branding import active_brand
    from main_ui import GitterburgApp
    from services.region_project import generate_region_model, generate_region_project, replace_region_in_project_model
    from ui_components.main_window_state import MainWindowInitialState
    from tools.capture_ui_screenshots import _grab_window_with_popups

    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv(active_brand().app_data_environment_variable, str(tmp_path))
    monkeypatch.setattr("services.app_data_paths._legacy_file_candidates", lambda name: ())
    monkeypatch.setattr(GitterburgApp, "check_for_updates_silent", lambda self: None)
    monkeypatch.setattr(GitterburgApp, "_schedule_left_panel_state_save", lambda self: None)
    dependencies = build_default_main_window_dependencies(generate_region_model, generate_region_project, replace_region_in_project_model)
    window = GitterburgApp(dependencies, MainWindowInitialState())
    try:
        window.show()
        window.switch_main_tab("texture")
        window.switch_sub_tab(mode)
        window.inputs["Texture Studio_live_preview"].setChecked(False)
        window.texture_operation_buttons["coating"].click()
        group = window.pattern_coating_group if mode == "Pattern" else window.texture_coating_group
        assert group.isVisible()
        motif = tmp_path / "coating.stl"
        trimesh.creation.box().export(motif)
        load = window.inputs[f"{mode}_coating_load"]
        assert load.isEnabled()
        monkeypatch.setattr("ui_components.texture_coating_controls.get_open_file_name", lambda *args: "")
        load.click()
        assert window.inputs[f"{mode}_coating_stl_path"].text() == ""
        monkeypatch.setattr("ui_components.texture_coating_controls.get_open_file_name", lambda *args: str(motif))
        load.click()
        assert window.inputs[f"{mode}_coating_shape"].currentText() == "STL"
        mesh = pv.Box(bounds=(-4, 4, -4, 4, -2, 0)).triangulate()
        window.current_mesh = mesh
        window.apply_render_settings(reset_camera=True)
        window.selection_controller.set_mesh(mesh)
        window.selection_controller.selected_face_indices = set(np.flatnonzero(mesh.face_normals[:, 2] > 0.9).tolist())
        preview = window.preview_advanced_brick_pattern if mode == "Pattern" else window.preview_texture_operation
        apply = window.apply_advanced_brick_pattern if mode == "Pattern" else window.apply_texture_operation
        preview()
        _settle_tasks(window)
        assert window._texture_preview_overlay is not None
        assert window.current_mesh.area == mesh.area
        apply()
        _settle_tasks(window)
        assert window.current_mesh.area > mesh.area
        assert "Area:" in window.status.text()
        assert len(window.texture_operation_tree.nodes) == 1
        artifact = Path(f"artifacts/ui_screenshots/{mode.replace(' ', '_')}_stl_coating_verified.png")
        artifact.parent.mkdir(parents=True, exist_ok=True)
        app.processEvents()

        assert _grab_window_with_popups(window).save(str(artifact))
        applied_area = window.current_mesh.area
        window.undo_texture_geometry()
        assert window.current_mesh.area == mesh.area
        window.redo_texture_geometry()
        assert window.current_mesh.area == applied_area
        node = window.texture_operation_tree.nodes[0]
        window.edit_texture_operation_node(node.identifier)
        _settle_tasks(window)
        assert window._selected_texture_operation() == "coating"
        assert window.inputs[f"{mode}_coating_size_mm"].value() == 2
        window.inputs[f"{mode}_coating_gap_mm"].setValue(1.5)
        state_path = tmp_path / "texture_project.json"
        state_path.write_text(json.dumps(window.collect_project_state()), encoding="utf-8")
        window.texture_operation_buttons["relief"].click()
        window.inputs[f"{mode}_coating_gap_mm"].setValue(4)
        window.inputs[f"{mode}_coating_stl_path"].setText("")
        window.inputs[f"{mode}_coating_shape"].setCurrentIndex(0)
        # Exercise the disk/input round trip independently of unrelated Gradient restore.
        window._restore_project_inputs(json.loads(state_path.read_text(encoding="utf-8")), 5)
        assert window._selected_texture_operation() == "coating"
        assert window.inputs[f"{mode}_coating_gap_mm"].value() == 1.5
        assert window.inputs[f"{mode}_coating_stl_path"].text() == str(motif)
        assert window.inputs[f"{mode}_coating_shape"].currentText() == "STL"
        if mode == "Pattern":
            assert not window.pattern_brick_group.isEnabled()
            assert window.inputs["Pattern_coating_size_mm"].isEnabled()
        _settle_tasks(window)
    finally:
        _settle_tasks(window)
        window.close()
        window.deleteLater()
        QTest.qWait(50)
        app.processEvents()


@pytest.mark.parametrize("mode", ["Pattern", "Texture Studio"])
def test_basic_primitive_controls_preview_apply_edit_and_reload(tmp_path, monkeypatch, mode):
    from application_composition import build_default_main_window_dependencies
    from branding import active_brand
    from main_ui import GitterburgApp
    from services.region_project import generate_region_model, generate_region_project, replace_region_in_project_model
    from services.texture.geometry_coating import BASIC_COATING_SHAPES
    from tools.capture_ui_screenshots import _grab_window_with_popups
    from ui_components.main_window_state import MainWindowInitialState
    from ui_components.texture_coating_controls import coating_options, restore_coating_options

    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv(active_brand().app_data_environment_variable, str(tmp_path))
    monkeypatch.setattr("services.app_data_paths._legacy_file_candidates", lambda name: ())
    for name in ("check_for_updates_silent", "_schedule_left_panel_state_save", "_save_left_panel_state"):
        monkeypatch.setattr(GitterburgApp, name, lambda self: None)
    dependencies = build_default_main_window_dependencies(generate_region_model, generate_region_project, replace_region_in_project_model)
    window = GitterburgApp(dependencies, MainWindowInitialState())
    try:
        window.show()
        window.switch_main_tab("texture")
        window.switch_sub_tab(mode)
        window.inputs["Texture Studio_live_preview"].setChecked(False)
        if mode == "Texture Studio":
            window.texture_operation_buttons["coating"].click()
        shape = window.inputs[f"{mode}_coating_shape"]
        assert tuple(shape.itemText(i) for i in range(len(BASIC_COATING_SHAPES))) == BASIC_COATING_SHAPES
        for primitive in BASIC_COATING_SHAPES:
            shape.setCurrentText(primitive)
            assert window._selected_texture_operation() == "coating"
            assert window.inputs[f"{mode}_coating_length_mm"].isEnabled() == (primitive == "Rectangular Prism")
        shape.setCurrentText("Sphere")
        window.inputs[f"{mode}_coating_embed_mm"].setValue(0.4)
        window.inputs[f"{mode}_coating_protrusion_mm"].setValue(2.6)
        assert window.inputs[f"{mode}_coating_size_mm"].value() == 3
        state = json.loads(json.dumps(window.collect_project_state()))
        window.inputs[f"{mode}_coating_embed_mm"].setValue(0.7)
        window.inputs[f"{mode}_coating_protrusion_mm"].setValue(1)
        keys = {key for key in state["inputs"] if key.startswith(f"{mode}_coating_")}
        window._apply_left_panel_input_values(state["inputs"], 5, keys)
        assert coating_options(window, mode)["size_mm"] == 3
        assert coating_options(window, mode)["protrusion_mm"] == 2.6
        window._restore_project_inputs(state, 5)
        assert coating_options(window, mode)["size_mm"] == 3
        assert coating_options(window, mode)["protrusion_mm"] == 2.6
        restore_coating_options(window, {"shape": "Rectangular Prism", "size_mm": 2,
                                        "length_mm": 3, "height_mm": 2.5, "embed_mm": 0.5}, mode)
        assert coating_options(window, mode)["protrusion_mm"] == 2
        source = pv.Box(bounds=(-4, 4, -4, 4, -2, 0)).triangulate()
        window.current_mesh = source
        window.apply_render_settings(reset_camera=True)
        window.selection_controller.set_mesh(source)
        window.selection_controller.selected_face_indices = set(np.flatnonzero(source.face_normals[:, 2] > 0.9).tolist())
        preview = window.preview_advanced_brick_pattern if mode == "Pattern" else window.preview_texture_operation
        apply = window.apply_advanced_brick_pattern if mode == "Pattern" else window.apply_texture_operation
        preview()
        _settle_tasks(window)
        assert window._texture_preview_overlay is not None
        apply()
        _settle_tasks(window)
        assert window.current_mesh.bounds[5] == pytest.approx(2)
        assert window.current_mesh.n_open_edges == 0
        node = window.texture_operation_tree.nodes[-1]
        window.inputs[f"{mode}_coating_length_mm"].setValue(7)
        window.edit_texture_operation_node(node.identifier)
        _settle_tasks(window)
        assert window.inputs[f"{mode}_coating_length_mm"].value() == 3
        artifact = Path("artifacts/ui_screenshots/basic_geometry")
        artifact.mkdir(parents=True, exist_ok=True)
        for width, height in ((1360, 880), (1120, 700)):
            window.resize(width, height)
            from PySide6.QtWidgets import QScrollArea
            group = window.pattern_coating_group if mode == "Pattern" else window.texture_coating_group
            for area in window.left_panel.findChildren(QScrollArea):
                if area.isVisible():
                    area.ensureWidgetVisible(group)
            QTest.qWait(100)
            assert _grab_window_with_popups(window).save(str(artifact / f"{mode.replace(' ', '_')}_{width}.png"))
    finally:
        _settle_tasks(window)
        window.close()
        window.deleteLater()
        QTest.qWait(50)
        app.processEvents()
