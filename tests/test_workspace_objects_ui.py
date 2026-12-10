"""Exercise object commands, worker handoffs and project files in the real app."""

import json
import os
import time
from dataclasses import asdict

os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import numpy as np
import pytest
from PySide6.QtTest import QTest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit, QPushButton

from services.workspace_objects import OBJECTS_STATE_KEY, object_surface, snapshot_surface


def _wait(window):
    deadline = time.monotonic() + 30
    while (window._background_tasks or getattr(window, "_gui_slice_tasks", set())) and time.monotonic() < deadline:
        QApplication.processEvents()
        QTest.qWait(20)
    assert not window._background_tasks, window.status.text()
    assert not getattr(window, "_gui_slice_tasks", set()), window.status.text()


def test_objects_dropdown_transfer_and_project_reopen(monkeypatch, tmp_path):
    from application_composition import build_default_main_window_dependencies
    from branding import active_brand
    from main_ui import GitterburgApp
    from services.region_project import generate_region_model, generate_region_project, replace_region_in_project_model
    from ui_components.main_window_state import MainWindowInitialState

    app = QApplication.instance() or QApplication([])
    if os.name == "nt" and app.platformName() == "offscreen":
        monkeypatch.setattr(GitterburgApp, "_initialize_preview_viewport", lambda self: None)
        monkeypatch.setattr(GitterburgApp, "apply_render_settings", lambda self, reset_camera: None)
    monkeypatch.setenv(active_brand().app_data_environment_variable, str(tmp_path))
    monkeypatch.setattr("services.app_data_paths._legacy_file_candidates", lambda name: ())
    monkeypatch.setattr(GitterburgApp, "check_for_updates_silent", lambda self: None)
    monkeypatch.setattr(GitterburgApp, "_schedule_left_panel_state_save", lambda self: None)
    def new_window():
        dependencies = build_default_main_window_dependencies(
            generate_region_model, generate_region_project, replace_region_in_project_model,
        )
        return GitterburgApp(dependencies, MainWindowInitialState())

    window = new_window()
    library = window.workspace_objects
    window.resize(window.minimumSize())
    window.show()
    app.processEvents()
    try:
        objects_button = window.workspace_objects_button
        control = window.workspace_objects_control
        for family in ("lattice", "tpms", "porous", "multiple", "regions", "texture", "fdm", "sla"):
            window.switch_main_tab(family)
            QTest.qWait(60)
            assert objects_button.isVisible()
            bar = window.feature_workbench.command_bar
            assert bar.rect().contains(control.geometry()), (family, bar.size(), control.geometry())
        QTest.mouseClick(objects_button, Qt.MouseButton.LeftButton)
        panel = window.workspace_objects_window
        assert panel.isVisible() and panel.windowType() == Qt.WindowType.Popup
        assert panel.geometry().bottom() < control.mapToGlobal(QPoint()).y()
        assert objects_button.isChecked()
        QTest.mouseClick(objects_button, Qt.MouseButton.LeftButton)
        assert not panel.isVisible() and not objects_button.isChecked()
        objects_button.click()
        assert panel.isVisible() and objects_button.isChecked()
        QTest.mouseClick(window.header_frame, Qt.MouseButton.LeftButton)
        assert not panel.isVisible() and not objects_button.isChecked()
        objects_button.click()
        QTest.keyClick(window.workspace_object_list, Qt.Key.Key_Escape)
        assert not panel.isVisible() and not objects_button.isChecked()
        window.switch_main_tab("lattice")
        app.processEvents()
        assert window.feature_workbench.command_bar.isAncestorOf(objects_button)
        assert not window.findChildren(QPushButton, "sampleNamingButton")
        entries = window.workspace_object_list
        add = window.workspace_object_add_button
        open_object = window.workspace_object_open_button
        delete = window.workspace_object_delete_button
        assert not open_object.isEnabled()
        assert not delete.isEnabled()
        window.feature_workbench.begin_solid("box")
        window.feature_workbench.apply_solid_properties(window.feature_workbench.pending_solid_spec)
        source = window.current_model
        points = source.vertices.copy()
        def unexpected_name_dialog(dialog):
            pytest.fail("Adding an object opened a naming dialog")

        monkeypatch.setattr(QInputDialog, "exec", unexpected_name_dialog)
        default_name = f"{window.current_mode} 01"
        QTest.mouseClick(add, Qt.MouseButton.LeftButton)
        _wait(window)
        assert not panel.isVisible() and not objects_button.isChecked()
        assert not add.text() and not add.icon().isNull()
        assert window._workspace_object_feedback.isActive()
        assert control.grab().save(str(tmp_path / "objects_saved.png"))
        QTest.qWait(1300)
        assert add.text() == "+"
        objects_button.click()
        assert panel.isVisible()
        item = entries.currentItem()
        identifier = item.data(Qt.ItemDataRole.UserRole)
        assert library.entries() == [(identifier, default_name)]
        point = entries.visualItemRect(item).center()
        QTest.mouseClick(entries.viewport(), Qt.MouseButton.LeftButton, pos=point)
        QTest.mouseDClick(entries.viewport(), Qt.MouseButton.LeftButton, pos=point)
        editor = entries.findChild(QLineEdit)
        assert editor is not None
        assert editor.parentWidget() is entries.viewport()
        assert not editor.hasFrame()
        assert entries.visualItemRect(item).contains(editor.geometry())
        assert panel.grab().save(str(tmp_path / "objects_inline_rename.png"))
        QTest.keyClicks(editor, "Cancelled")
        QTest.keyClick(editor, Qt.Key.Key_Escape)
        app.processEvents()
        assert library.entries() == [(identifier, default_name)]
        QTest.mouseDClick(entries.viewport(), Qt.MouseButton.LeftButton, pos=point)
        editor = entries.viewport().focusWidget()
        assert isinstance(editor, QLineEdit)
        QTest.keyClicks(editor, "My box")
        QTest.keyClick(editor, Qt.Key.Key_Return)
        app.processEvents()
        assert library.entries() == [(identifier, "My box")]
        window.switch_main_tab("texture")
        window.switch_sub_tab("Texture Studio")
        open_object.click()
        _wait(window)
        assert window.current_mode == "Texture Studio", window.status.text()
        assert len(library.entries()) == 1, window.status.text()
        np.testing.assert_array_equal(window.current_mesh.points, points)
        np.testing.assert_array_equal(source.vertices, points)
        window.current_mesh.points += 3
        record = library.get(library.entries()[0][0])
        np.testing.assert_array_equal(object_surface(record).value.points, points)
        # Store the edited Texture result as another independent object.
        panel.close()
        add.click()
        _wait(window)
        assert len(library.entries()) == 2
        assert not panel.isVisible()
        objects_button.click()
        assert [entries.item(i).text() for i in range(entries.count())] == ["Texture Studio 02", "My box"]
        path = tmp_path / "objects.ald.json"
        window._write_project_file(str(path))
        _wait(window)
        state = json.loads(path.read_text(encoding="utf-8"))
        assert OBJECTS_STATE_KEY not in state
        other_project = tmp_path / "other.ald.json"
        other_project.write_text(json.dumps(state), encoding="utf-8")
        window._read_project_file(str(other_project))
        _wait(window)
        assert window.current_project_path == str(other_project)
        assert len(library.entries()) == 2, window.status.text()
        window.show_workspace_objects()
        entries.setCurrentRow(1)
        open_object.click()
        _wait(window)
        np.testing.assert_array_equal(window.current_mesh.points, points)
        # The shortcut requires a current surface. The product action can still generate one.
        window.switch_main_tab("tpms")
        window.switch_sub_tab("Normal")
        for key, value in (("length", "4"), ("width", "4"), ("height", "4"), ("cell", "2"), ("mesh", "0.5")):
            field = window.inputs.get(f"Normal_{key}")
            if field is not None and hasattr(field, "setText"):
                field.setText(value)
        window.current_model = None
        window.current_mesh = None
        window.current_product_cache_key = None
        tpms_default_name = f"{window.current_mode} 03"
        panel.close()
        add.click()
        _wait(window)
        assert len(library.entries()) == 2 and add.text() == "+"
        assert not window.generation_lifecycle.has_active_thread()
        window.add_workspace_object()
        deadline = time.monotonic() + 60
        while (window.generation_lifecycle.has_active_thread() or window._background_tasks) and time.monotonic() < deadline:
            app.processEvents()
            QTest.qWait(20)
        assert len(library.entries()) == 3, window.status.text()
        assert window.current_main_tab == "tpms"
        record = library.get(library.entries()[-1][0])
        surface = object_surface(record).value
        assert surface.n_cells > 12
        assert entries.currentItem().data(Qt.ItemDataRole.UserRole) == record.identifier

        window.switch_main_tab("texture")
        window.switch_sub_tab("Pattern")
        open_object.click()
        _wait(window)
        assert window.current_mode == "Pattern"
        np.testing.assert_array_equal(window.current_mesh.points, surface.points)

        window.switch_main_tab("fdm")
        open_object.click()
        _wait(window)
        assert window.current_main_tab == "fdm"
        assert window.current_mode == "FDM"
        np.testing.assert_array_equal(window.current_mesh.points, surface.points)
        assert window.current_model is None
        assert window.apply_fdm_printing_settings()
        _wait(window)
        assert "fdm_printing" in window.current_model.profile

        window.switch_main_tab("sla")
        open_object.click()
        _wait(window)
        plate = window.sla_slicer_controls.plate
        # Without a selected group the opened object lands ungrouped on the build plate.
        from ui_components.sla_plate_controls import _SPECIMEN_ROLE
        specimen_item = plate.tree.currentItem()
        assert specimen_item is not None and specimen_item.data(0, _SPECIMEN_ROLE) is not None
        assert plate.has_specimens()
        np.testing.assert_array_equal(window.current_mesh.points, surface.points)

        assert entries.currentItem().data(Qt.ItemDataRole.UserRole) == record.identifier
        window.show_workspace_objects()
        assert panel.grab().save(str(tmp_path / "objects_window.png"))
        assert control.grab().save(str(tmp_path / "objects_control.png"))
        panel.close()
        assert not panel.isVisible()
        assert not objects_button.isChecked()
        QTest.mouseClick(objects_button, Qt.MouseButton.LeftButton)
        assert panel.isVisible()
        assert panel.geometry().bottom() < control.mapToGlobal(QPoint()).y()

        window.switch_main_tab("texture")
        entries.setCurrentRow(2)
        open_object.click()
        _wait(window)
        selected_id = library.entries()[0][0]
        deleted_record = library.get(selected_id)
        displayed_mesh = window.current_mesh
        assert entries.currentRow() == 2
        delete.click()
        _wait(window)
        assert library.get(selected_id) is None
        assert library.get(record.identifier) is not None
        assert window.current_mesh is displayed_mesh
        assert len(library.entries()) == 2
        assert not delete.isEnabled()
        assert all(entries.item(i).data(Qt.ItemDataRole.UserRole) != selected_id for i in range(entries.count()))

        legacy = snapshot_surface(displayed_mesh, "Legacy box", "Normal", {}).value
        state[OBJECTS_STATE_KEY] = [asdict(deleted_record), asdict(legacy)]
        legacy_project = tmp_path / "legacy.ald.json"
        legacy_project.write_text(json.dumps(state), encoding="utf-8")
        window._read_project_file(str(legacy_project))
        _wait(window)
        assert window.current_project_path == str(legacy_project)
        assert library.contains(legacy.identifier)
        assert entries.findItems("Legacy box", Qt.MatchFlag.MatchExactly)
        assert not library.contains(selected_id)
        window.current_language = "TR"
        window.refresh_workspace_object_labels()
        assert (objects_button.accessibleName(), delete.text()) == ("Nesneler", "Sil")
        assert add.accessibleName() == "G\u00f6r\u00fcnen modeli Nesneler'e ekle"
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()

    reopened = new_window()
    try:
        assert not reopened.current_project_path
        reopened.show()
        app.processEvents()
        reopened.show_workspace_objects()
        app.processEvents()
        entries = reopened.workspace_object_list
        assert [entries.item(i).text() for i in range(entries.count())] == [
            "Legacy box", tpms_default_name, "Texture Studio 02",
        ]
    finally:
        reopened.close()
        reopened.deleteLater()
        app.processEvents()
