"""Exercise object commands, worker handoffs and project files in the real app."""

import json
import os
import time
from dataclasses import asdict

os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import numpy as np
from PySide6.QtTest import QTest
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QInputDialog, QPushButton

from services.workspace_objects import OBJECTS_STATE_KEY, object_surface, snapshot_surface
from ui_components.button_layout_constants import STANDARD_ACTION_BUTTON_MIN_WIDTH, STANDARD_BUTTON_TEXT_PADDING


def _accept_object_name(dialog, name):
    buttons = dialog.findChild(QDialogButtonBox).buttons()
    assert len(buttons) == 2
    assert buttons[0].minimumWidth() == buttons[1].minimumWidth()
    for button in buttons:
        assert button.minimumWidth() >= STANDARD_ACTION_BUTTON_MIN_WIDTH
        assert button.minimumWidth() >= button.fontMetrics().horizontalAdvance(button.text()) + STANDARD_BUTTON_TEXT_PADDING
    dialog.setTextValue(name)
    return QInputDialog.DialogCode.Accepted


def _wait(window):
    deadline = time.monotonic() + 30
    while (window._background_tasks or getattr(window, "_gui_slice_tasks", set())) and time.monotonic() < deadline:
        QApplication.processEvents()
        QTest.qWait(20)
    assert not window._background_tasks, window.status.text()
    assert not getattr(window, "_gui_slice_tasks", set()), window.status.text()


def test_solid_menu_to_texture_and_project_reopen(monkeypatch, tmp_path):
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
        for family in ("lattice", "tpms", "porous", "multiple", "regions", "texture", "printing"):
            window.switch_main_tab(family)
            app.processEvents()
            assert objects_button.isVisible()
            assert objects_button.parentWidget().rect().contains(objects_button.geometry())
        opened_menus = []

        def close_objects_menu():
            opened_menus.append(objects_button.menu().isVisible())
            objects_button.menu().close()

        QTimer.singleShot(200, close_objects_menu)
        QTest.mouseClick(objects_button, Qt.MouseButton.LeftButton)
        QTest.qWait(250)
        assert opened_menus == [True]
        window.switch_main_tab("lattice")
        app.processEvents()
        assert window.sticky_output_btn.menu().actions()[-2].menu() is window.workspace_objects_menu
        assert window.sticky_output_btn.menu().actions()[-1].objectName() == "sampleSettingsAction"
        assert not window.findChildren(QPushButton, "workspaceObjectsPlusButton")
        assert not window.findChildren(QPushButton, "sampleNamingButton")
        menu = objects_button.menu()
        add, send, delete, separator = menu.actions()
        assert not delete.isEnabled()
        assert not separator.isVisible()
        window.feature_workbench.begin_solid("box")
        window.feature_workbench.apply_solid_properties(window.feature_workbench.pending_solid_spec)
        source = window.current_model
        points = source.vertices.copy()
        monkeypatch.setattr(QInputDialog, "exec", lambda dialog: _accept_object_name(dialog, "My box"))
        send.trigger()
        _wait(window)
        assert window.current_mode == "Texture Studio", window.status.text()
        assert len(library.entries()) == 1, window.status.text()
        np.testing.assert_array_equal(window.current_mesh.points, points)
        np.testing.assert_array_equal(source.vertices, points)
        window.current_mesh.points += 3
        record = library.get(library.entries()[0][0])
        np.testing.assert_array_equal(object_surface(record).value.points, points)
        # Store the edited Texture result as another independent object.
        add.trigger()
        _wait(window)
        assert len(library.entries()) == 2
        assert [action.text() for action in menu.actions()[4:]] == ["My box", "My box-02"]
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
        menu.aboutToShow.emit()
        menu.actions()[4].trigger()
        _wait(window)
        np.testing.assert_array_equal(window.current_mesh.points, points)
        # Add Object runs full TPMS production when there is no completed product.
        window.switch_main_tab("tpms")
        window.switch_sub_tab("Normal")
        for key, value in (("length", "4"), ("width", "4"), ("height", "4"), ("cell", "2"), ("mesh", "0.5")):
            control = window.inputs.get(f"Normal_{key}")
            if control is not None and hasattr(control, "setText"):
                control.setText(value)
        window.current_model = None
        window.current_mesh = None
        window.current_product_cache_key = None
        monkeypatch.setattr(QInputDialog, "exec", lambda dialog: _accept_object_name(dialog, "TPMS sample"))
        add.trigger()
        deadline = time.monotonic() + 60
        while (window.generation_lifecycle.has_active_thread() or window._background_tasks) and time.monotonic() < deadline:
            app.processEvents()
            QTest.qWait(20)
        assert len(library.entries()) == 3, window.status.text()
        assert window.current_main_tab == "tpms"
        record = library.get(library.entries()[-1][0])
        surface = object_surface(record).value
        assert surface.n_cells > 12
        assert separator.isVisible()
        assert menu.actions()[-1].data() == record.identifier

        window.switch_main_tab("texture")
        window.switch_sub_tab("Pattern")
        menu.actions()[-1].trigger()
        _wait(window)
        assert window.current_mode == "Pattern"
        np.testing.assert_array_equal(window.current_mesh.points, surface.points)

        window.switch_main_tab("printing")
        menu.actions()[-1].trigger()
        _wait(window)
        assert window.current_main_tab == "printing"
        assert window.current_mode == "FDM"
        np.testing.assert_array_equal(window.current_mesh.points, surface.points)
        np.testing.assert_array_equal(window.printing_target_model.vertices, surface.points)
        assert "TPMS sample" in window.printing_target_summary_label.text()
        assert window.apply_fdm_printing_settings()
        _wait(window)
        assert "fdm_printing" in window.current_model.profile

        def capture_objects_menu():
            menu.grab().save(str(tmp_path / "objects_menu.png"))
            menu.close()

        QTimer.singleShot(200, capture_objects_menu)
        QTest.mouseClick(objects_button, Qt.MouseButton.LeftButton)
        QTest.qWait(250)
        assert (tmp_path / "objects_menu.png").is_file()
        assert menu.actions()[-1].isChecked()

        window.switch_main_tab("texture")
        menu.actions()[4].trigger()
        _wait(window)
        selected_id = library.entries()[0][0]
        deleted_record = library.get(selected_id)
        displayed_mesh = window.current_mesh
        assert menu.actions()[4].isChecked()
        delete.trigger()
        _wait(window)
        assert library.get(selected_id) is None
        assert library.get(record.identifier) is not None
        assert window.current_mesh is displayed_mesh
        assert len(library.entries()) == 2
        assert not delete.isEnabled()
        assert all(action.data() != selected_id for action in menu.actions())

        legacy = snapshot_surface(displayed_mesh, "Legacy box", "Normal", {}).value
        state[OBJECTS_STATE_KEY] = [asdict(deleted_record), asdict(legacy)]
        legacy_project = tmp_path / "legacy.ald.json"
        legacy_project.write_text(json.dumps(state), encoding="utf-8")
        window._read_project_file(str(legacy_project))
        _wait(window)
        assert window.current_project_path == str(legacy_project)
        assert library.contains(legacy.identifier)
        assert not library.contains(selected_id)
        window.current_language = "TR"
        window.refresh_workspace_object_labels()
        assert (menu.title(), add.text(), delete.text()) == ("Nesneler", "Nesne ekle...", "Nesneyi sil")
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()

    reopened = new_window()
    try:
        assert not reopened.current_project_path
        assert [action.text() for action in reopened.workspace_objects_menu.actions()[4:]] == [
            "My box-02", "TPMS sample", "Legacy box",
        ]
    finally:
        reopened.close()
        reopened.deleteLater()
        app.processEvents()
