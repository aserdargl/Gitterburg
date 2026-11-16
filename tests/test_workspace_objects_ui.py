"""Exercise object commands, worker handoffs and project files in the real app."""

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import numpy as np
import pytest
from PySide6.QtTest import QTest
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox, QPushButton

from services.workspace_objects import object_surface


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
        pytest.skip("Windows VTK integration requires QT_QPA_PLATFORM=windows in a separate process.")
    monkeypatch.setenv(active_brand().app_data_environment_variable, str(tmp_path))
    monkeypatch.setattr("services.app_data_paths._legacy_file_candidates", lambda name: ())
    monkeypatch.setattr(GitterburgApp, "check_for_updates_silent", lambda self: None)
    monkeypatch.setattr(GitterburgApp, "_schedule_left_panel_state_save", lambda self: None)
    dependencies = build_default_main_window_dependencies(
        generate_region_model, generate_region_project, replace_region_in_project_model,
    )
    window = GitterburgApp(dependencies, MainWindowInitialState())
    window.show()
    app.processEvents()
    try:
        objects_button = window.workspace_objects_button
        for family in ("lattice", "tpms", "porous", "multiple", "regions"):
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
        for output in (window.header_output_button, window.sticky_output_btn):
            assert output.menu().actions()[-2].menu() is window.workspace_objects_menu
            assert output.menu().actions()[-1].objectName() == "sampleSettingsAction"
        assert not window.findChildren(QPushButton, "workspaceObjectsPlusButton")
        assert not window.findChildren(QPushButton, "sampleNamingButton")
        window.switch_main_tab("texture")
        window.switch_sub_tab("Texture Studio")
        seen = []

        def close_empty_objects_message():
            dialog = QApplication.activeModalWidget()
            if isinstance(dialog, QMessageBox):
                seen.append((dialog.text(), dialog.informativeText()))
                dialog.grab().save(str(tmp_path / "objects_empty.png"))
                dialog.accept()

        QTimer.singleShot(200, close_empty_objects_message)
        window.findChild(QPushButton, "workspaceObjectsButton").click()
        assert seen and "No saved objects" in seen[0][0]
        assert "Objects > Add current to Objects" in seen[0][1]
        assert not window.workspace_objects.objects()
        window.switch_main_tab("lattice")
        window.feature_workbench.begin_solid("box")
        window.feature_workbench.apply_solid_properties(window.feature_workbench.pending_solid_spec)
        source = window.current_model
        points = source.vertices.copy()
        monkeypatch.setattr(QInputDialog, "getText", lambda *args, **kwargs: ("My box", True))
        objects_button.menu().actions()[1].trigger()
        _wait(window)
        assert window.current_mode == "Texture Studio", window.status.text()
        assert len(window.workspace_objects.objects()) == 1, window.status.text()
        np.testing.assert_array_equal(window.current_mesh.points, points)
        np.testing.assert_array_equal(source.vertices, points)
        window.current_mesh.points += 3
        record = window.workspace_objects.objects()[0]
        np.testing.assert_array_equal(object_surface(record).value.points, points)
        # Store the edited Texture result as another independent object.
        objects_button.menu().actions()[0].trigger()
        _wait(window)
        assert len(window.workspace_objects.objects()) == 2
        path = tmp_path / "objects.ald.json"
        window._write_project_file(str(path))
        _wait(window)
        assert path.is_file()
        assert window.workspace_objects.restore([]).is_success
        window._read_project_file(str(path))
        _wait(window)
        assert len(window.workspace_objects.objects()) == 2, window.status.text()
        monkeypatch.setattr(QInputDialog, "getItem", lambda *args, **kwargs: (args[3][0], True))
        window.choose_workspace_object()
        _wait(window)
        np.testing.assert_array_equal(window.current_mesh.points, points)
        # A generative workspace must finish full production before the transfer.
        window.switch_main_tab("tpms")
        window.switch_sub_tab("Normal")
        for key, value in (("length", "4"), ("width", "4"), ("height", "4"), ("cell", "2"), ("mesh", "0.5")):
            control = window.inputs.get(f"Normal_{key}")
            if control is not None and hasattr(control, "setText"):
                control.setText(value)
        window.current_model = None
        window.current_mesh = None
        window.current_product_cache_key = None
        objects_button.menu().actions()[1].trigger()
        deadline = time.monotonic() + 60
        while (window.generation_lifecycle.has_active_thread() or window._background_tasks) and time.monotonic() < deadline:
            app.processEvents()
            QTest.qWait(20)
        assert len(window.workspace_objects.objects()) == 3, window.status.text()
        assert window.current_mode == "Texture Studio"
        assert window.current_mesh.n_cells > 12
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
