"""Exercise Architectural selection, preview, Apply, edit and input reload."""

import pytest

import json
import time

import numpy as np
import pyvista as pv
from PySide6.QtTest import QTest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QScrollArea


pytestmark = pytest.mark.vtk_render

def _settle(window):
    deadline = time.monotonic() + 30
    while window._background_tasks and time.monotonic() < deadline:
        QTest.qWait(20)
    assert not window._background_tasks
    QApplication.processEvents()


def test_architectural_preview_apply_edit_and_reload(tmp_path, monkeypatch):
    from application_composition import build_default_main_window_dependencies
    from branding import active_brand
    from main_ui import GitterburgApp
    from services.region_project import generate_region_model, generate_region_project, replace_region_in_project_model
    from services.texture.architectural_patterns import ARCHITECTURAL_LABELS
    from services.texture.geometry_coating import BASIC_COATING_SHAPES
    from tools.capture_ui_screenshots import _grab_window_with_popups
    from ui_components.main_window_state import MainWindowInitialState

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
        window.switch_sub_tab("Pattern")
        from ui_components.collapsible_group_box import StaticSectionGroupBox
        sections = window.page_meta["Pattern"]["section_titles"]
        for group in (*sections.values(), window.pattern_coating_group):
            assert isinstance(group, StaticSectionGroupBox)
            margins = group.layout().contentsMargins()
            QTest.mouseClick(group, Qt.MouseButton.LeftButton, pos=QPoint(12, 12))
            QTest.keyClick(group, Qt.Key.Key_Space)
            assert group.layout().contentsMargins() == margins
            assert group.maximumHeight() > 1000
        preview = window.inputs["Pattern_preview_btn"]
        assert preview.text() == "Preview"
        tree = window.inputs["Pattern_operation_tree"]._tree
        assert not window.inputs["Pattern_undo_btn"].isEnabled()
        shape = window.inputs["Pattern_coating_shape"]
        assert [shape.itemText(i) for i in range(shape.count())] == [*BASIC_COATING_SHAPES, *ARCHITECTURAL_LABELS.values(), "STL"]
        for kind in ("roof_tiles", "stone_wall"):
            shape.setCurrentText(ARCHITECTURAL_LABELS[kind])
            assert window.pattern_brick_group.isEnabled()
            assert not window.inputs["Pattern_coating_size_mm"].isEnabled()
            for name, value in (("brick_width", 2), ("brick_height", 1.5), ("joint_width", 0.15), ("relief_depth", 0.5)):
                window.inputs[f"Pattern_{name}"].setValue(value)
            gap_toggle = window.inputs["Pattern_joint_enabled"]
            gap_toggle.setChecked(False)
            assert not window.inputs["Pattern_joint_width"].isEnabled()
            assert window._advanced_brick_definition().joint_mm == 0
            gap_toggle.setChecked(True)
            assert window.inputs["Pattern_joint_width"].isEnabled()
            assert window._advanced_brick_definition().joint_mm == 0.15
            if kind == "stone_wall":
                gap_toggle.setChecked(False)
            window.advanced_brick_color = "#A69B88" if kind == "stone_wall" else "#C2410C"
            source = pv.Box(bounds=(-4, 4, -3, 3, -1, 0)).triangulate()
            window.current_mesh = source.copy()
            window.apply_render_settings(reset_camera=True)
            window.selection_controller.set_mesh(window.current_mesh)
            window.selection_controller.selected_face_indices = set(np.flatnonzero(source.face_normals[:, 2] > 0.9).tolist())
            count_before_preview = len(window.texture_operation_tree.nodes)
            preview.click()
            _settle(window)
            assert len(window.texture_operation_tree.nodes) == count_before_preview
            assert window.current_mesh.n_cells == source.n_cells
            assert window.status.text() == "Visual texture preview ready. Apply creates printable geometry."
            window.apply_advanced_brick_pattern()
            _settle(window)
            assert window.current_mesh.n_cells > source.n_cells
            assert window.current_mesh.n_open_edges == 0
            assert window._advanced_brick_edit_state.pattern.kind == kind
            assert tree.topLevelItem(0).child(0).text(0) == f"1. {ARCHITECTURAL_LABELS[kind]} Pattern"
            assert tree.topLevelItem(0).child(0).text(1) == "Current"
            applied_count = window.current_mesh.n_cells
            window.undo_texture_geometry()
            assert window.current_mesh.n_cells == source.n_cells
            assert tree.topLevelItem(0).child(0).text(1) == "Undone"
            assert window.inputs["Pattern_redo_btn"].isEnabled()
            window.redo_texture_geometry()
            assert window.current_mesh.n_cells == applied_count
            artifact = tmp_path / "screenshots"
            artifact.mkdir(parents=True, exist_ok=True)
            for width, height in ((1360, 880), (1120, 700)):
                window.resize(width, height)
                for area in window.left_panel.findChildren(QScrollArea):
                    if area.isVisible():
                        area.ensureWidgetVisible(window.inputs["Pattern_joint_enabled"])
                QTest.qWait(100)
                assert _grab_window_with_popups(window).save(str(artifact / f"{kind}_{width}.png"))
            state = json.loads(json.dumps(window.collect_project_state()))
            shape.setCurrentText("Brick")
            window._restore_project_inputs(state, 5)
            assert shape.currentText() == ARCHITECTURAL_LABELS[kind]
            assert gap_toggle.isChecked() == (kind != "stone_wall")
            shape.setCurrentText("Brick")
            window.edit_applied_advanced_brick_pattern()
            assert shape.currentText() == ARCHITECTURAL_LABELS[kind]
            assert window.current_mesh.n_cells == source.n_cells
            assert window.texture_operation_tree.cursor == -1
        window.apply_advanced_brick_pattern()
        _settle(window)
        shape.setCurrentText("Roof Tiles")
        mesh = window.current_mesh
        source_faces = mesh.cell_data["BrickRegion"] == 0
        window.selection_controller.selected_face_indices = set(np.flatnonzero(source_faces & (mesh.face_normals[:, 0] > 0.9)).tolist())
        window.apply_advanced_brick_pattern()
        _settle(window)
        root = tree.topLevelItem(0)
        assert root.childCount() == 2
        assert [root.child(i).text(0) for i in range(2)] == ["1. Stone Wall Pattern", "2. Roof Tiles Pattern"]
        assert [root.child(i).text(1) for i in range(2)] == ["Applied", "Current"]
        window.inputs["Pattern_undo_btn"].click()
        assert tree.topLevelItem(0).child(1).text(1) == "Undone"
        window.inputs["Pattern_redo_btn"].click()
        assert tree.topLevelItem(0).child(1).text(1) == "Current"
        for width, height in ((1360, 880), (1120, 700)):
            window.resize(width, height)
            QTest.qWait(100)
            for area in window.left_panel.findChildren(QScrollArea):
                if area.isVisible():
                    area.ensureWidgetVisible(tree)
                    area.verticalScrollBar().setValue(area.verticalScrollBar().maximum())
            QTest.qWait(100)
            assert _grab_window_with_popups(window).save(str(artifact / f"history_{width}.png"))
        _settle(window)
    finally:
        _settle(window)
        window.close()
        window.deleteLater()
        QTest.qWait(50)
        app.processEvents()
