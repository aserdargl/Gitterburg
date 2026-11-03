"""Exercise native optimization through the actual main window with isolated state."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUTPUT = ROOT / "artifacts" / "topology_validation"
for variable, folder in (("GITTERBURG_APP_DATA_DIR", "state"), ("APPDATA", "appdata"), ("LOCALAPPDATA", "localappdata")):
    os.environ[variable] = str(OUTPUT / folder)


def verify_entity_picking(window, settle):
    """Click real projected model entities through Qt and inspect assignment lifecycle."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialogButtonBox
    from tools.capture_ui_screenshots import _grab_application_widget

    workspace = window.topology_workspace
    widget = window.preview_vtk_widget

    def screen_point(position):
        renderer = window.plotter.renderer
        renderer.SetWorldPoint(*position, 1)
        renderer.WorldToDisplay()
        x, y, _ = renderer.GetDisplayPoint()
        width, height = window.preview_interactor.GetRenderWindow().GetSize()
        return QPoint(round(x * widget.width() / width), round((height - 1 - y) * widget.height() / height))

    for method, position, attribute in (("Point", (4, 2, 2), "point_ids"),
                                        ("Line", (4, 1, 2), "edges"),
                                        ("Surface", (4, 1, 1), "face_ids")):
        window.resize(1360, 880)
        settle()
        workspace.edit_region()
        dialog = workspace._region_dialog
        dialog.kind.setCurrentText("Force")
        dialog.selection_method.setCurrentText(method)
        window.set_camera_view("Iso")
        settle()
        assert QApplication.activeModalWidget() is None
        assert workspace.picker.active and widget.isEnabled()
        location = screen_point(position)
        QTest.mouseClick(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, location)
        settle()
        assert getattr(dialog.region(), attribute), f"{method} hit failed at {location}"
        # Repeated clicks toggle the same selection, then Clear resets it.
        QTest.mouseClick(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, location)
        settle()
        assert not getattr(dialog.region(), attribute)
        assert not dialog.buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled()
        QTest.mouseClick(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, location)
        settle()
        dialog.clear_button.click()
        assert not getattr(dialog.region(), attribute)
        QTest.mouseClick(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, location)
        settle()
        additional = {"Point": (0, 2, 2), "Line": (2, 2, 2), "Surface": (2, 1, 2)}[method]
        count_before = len(getattr(dialog.region(), attribute))
        QTest.mouseClick(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, screen_point(additional))
        settle()
        assert len(getattr(dialog.region(), attribute)) > count_before, f"{method} multi-selection failed"
        before = dialog.region()
        # Empty-space clicks and camera drags cannot change the assignment.
        QTest.mouseClick(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(4, 4))
        QTest.mousePress(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, location)
        QTest.mouseMove(widget, location + QPoint(18, 12))
        QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, location + QPoint(18, 12))
        settle()
        assert dialog.region() == before
        window.set_camera_view("Iso")
        settle()
        for name, size in (("default", (1360, 880)), ("minimum", (1120, 700))):
            window.resize(*size)
            settle()
            dialog.grab().save(str(OUTPUT / f"region_dialog_{method.lower()}_{name}.png"))
            _grab_application_widget(window, window).save(str(OUTPUT / f"region_selection_{method.lower()}_{name}.png"))
            assert dialog.height() < window.height()
        dialog.accept()
        settle()
        assert not workspace.editing and not workspace.picker.active
        assert workspace.regions[-1].selection == method
        assert getattr(workspace.regions[-1], attribute) == getattr(before, attribute)
        saved = workspace.regions[-1]
        # Idle highlight state is also released when the window prepares to close.
        from vtkmodules.vtkRenderingCore import vtkPolyDataMapper
        previous_offset_mode = workspace.picker._offset_mode
        assert workspace.prepare_close()
        assert vtkPolyDataMapper.GetResolveCoincidentTopology() == previous_offset_mode
        workspace.highlight_region(len(workspace.regions) - 1)
        workspace.edit_region(True)
        assert workspace._region_dialog.region() == saved
        workspace._region_dialog.forces[2].setValue(-250)
        workspace._region_dialog.reject()
        settle()
        assert workspace.regions[-1] == saved
    # A coordinate draft still accepts direct limits, without starting a picker.
    workspace.edit_region()
    dialog = workspace._region_dialog
    assert dialog.selection_method.currentText() == "Coordinates" and not workspace.picker.active
    dialog.bounds[1].setValue(25)
    dialog.accept()
    settle()
    assert workspace.regions[-1].bounds[1] == 0.25
    # Switching main tabs while an editor is open cancels the draft and detaches it.
    workspace.edit_region()
    workspace._region_dialog.selection_method.setCurrentText("Point")
    count = len(workspace.regions)
    window.switch_main_tab("lattice")
    settle()
    assert not workspace.editing and not workspace.picker.active
    assert len(workspace.regions) == count
    window.switch_main_tab("topology")
    settle()
    workspace.set_source(workspace.source.copy(deep=True), "imported_solid.stl")
    assert not workspace.regions and workspace.picker.region is None


def main():
    """Import, optimize, inspect, export and restore a generated workspace."""
    import numpy as np
    import pyvista as pv
    from PySide6.QtWidgets import QApplication
    from application_composition import build_default_main_window_dependencies
    from main_ui import GitterburgApp
    from services.region_project import generate_region_model, generate_region_project, replace_region_in_project_model
    from services.topology_models import TopologyRegion
    from services.solid_primitive_constants import SOLID_SURFACE_XY
    from ui_components.main_window_state import MainWindowInitialState
    from tools.capture_ui_screenshots import _grab_application_widget

    OUTPUT.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    GitterburgApp.check_for_updates_silent = lambda self: None
    GitterburgApp._schedule_left_panel_state_save = lambda self: None
    GitterburgApp._save_left_panel_state = lambda self: None
    window = GitterburgApp(build_default_main_window_dependencies(generate_region_model, generate_region_project,
                                                                 replace_region_in_project_model), MainWindowInitialState())
    window.show()

    def settle(seconds=0.15):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.005)

    def wait_job():
        end = time.monotonic() + 90
        while window.topology_workspace.busy and time.monotonic() < end:
            settle(0.02)
        assert not window.topology_workspace.busy, "Worker exceeded validation timeout"
        settle()

    try:
        settle()
        window.feature_workbench.add_solid("box", SOLID_SURFACE_XY)
        settle()
        original_mesh, original_model = window.current_mesh, window.current_model
        original_points = original_mesh.points.copy()
        window.switch_main_tab("topology")
        settle()
        workspace, page = window.topology_workspace, window.topology_page
        assert window.current_main_tab == "topology"
        assert window.stacked_widget.isVisible()
        assert not window.feature_workbench.solid_properties.isVisible()
        workspace.use_current_model()
        assert workspace.source is not original_mesh
        source_path = OUTPUT / "imported_solid.stl"
        pv.Box(bounds=(0, 4, 0, 2, 0, 2)).triangulate().save(source_path)
        workspace.import_path(str(source_path))
        wait_job()
        assert workspace.source is not None, page.status.text()
        assert workspace.source.bounds[1] == 4
        verify_entity_picking(window, settle)
        workspace.regions = [TopologyRegion("Fixed", (0, 0.01, 0, 1, 0, 1)),
                             TopologyRegion("Force", (0.99, 1, 0, 1, 0, 1))]
        workspace._refresh_regions()
        page.fields["resolution"].setValue(8)
        page.fields["iterations"].setValue(30)
        page.fields["volume_fraction"].setValue(0.65)
        workspace.optimize()
        assert not page.fields["young"].isEnabled()
        # A running workspace may continue while another main tab is selected.
        window.switch_main_tab("lattice")
        settle()
        assert window.current_mesh is original_mesh
        window.switch_main_tab("topology")
        wait_job()
        assert workspace.output is not None, page.status.text()
        assert workspace.output.surface is not None, workspace.output.message
        assert page.export_button.isEnabled()
        assert page.fields["young"].isEnabled()
        window.set_camera_view("Iso")
        settle()
        actor = workspace.viewport.actor
        assert actor.dataset.GetNumberOfCells() == workspace.output.surface.n_cells
        assert window.plotter.renderer.GetViewProps().GetNumberOfItems() == 1
        for name, size in (("default", (1360, 880)), ("minimum", (1120, 700))):
            window.resize(*size)
            settle()
            _grab_application_widget(window, window).save(str(OUTPUT / f"topology_result_{name}.png"))
            assert not page.actions.isHidden()
            assert page.actions.geometry().right() < window.width()
        result = workspace.output
        result.surface.save(OUTPUT / "optimized.stl")
        assert pv.read(OUTPUT / "optimized.stl").clean().n_open_edges == 0
        window.switch_main_tab("lattice")
        settle()
        assert window.current_mesh is original_mesh and window.current_model is original_model
        assert np.array_equal(original_mesh.points, original_points)
        assert page.actions.isHidden()
        assert workspace.viewport._saved_props is None
        assert window.plotter.renderer.HasViewProp(window.current_mesh_actor)
        _grab_application_widget(window, window).save(str(OUTPUT / "restored_workspace.png"))
        window.switch_main_tab("topology")
        page.fields["volume_fraction"].setValue(0.7)
        assert workspace.output is None and not page.export_button.isEnabled()
        workspace.optimize()
        workspace.cancel()
        wait_job()
        assert workspace.output is None and "cancelled" in page.status.text()
        # Closing during a request must defer destruction until native work ends.
        workspace.optimize()
        window.close()
        assert workspace._closing
        wait_job()
        assert not window.isVisible()
        summary = {"iterations": len(result.history), "initial_compliance": result.initial_compliance,
                   "final_compliance": result.final_compliance, "retained_fraction": result.retained_fraction,
                   "mass_grams": result.mass_grams, "max_displacement_mm": result.max_displacement,
                   "restored_source": True, "cancelled": True, "safe_close": True, "entity_picking": True}
        (OUTPUT / "verification.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(summary))
    finally:
        window.close()
        settle()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
