"""Reproduce TestPlate preparation failures and verify visible recovery in the real UI."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "artifacts" / "topology_testplate"
sys.path.insert(0, str(ROOT))
for variable, name in (("GITTERBURG_APP_DATA_DIR", "state"), ("APPDATA", "appdata"), ("LOCALAPPDATA", "localappdata")):
    os.environ[variable] = str(OUTPUT / name)


def main():
    """Run the named user model at default settings without touching live state."""
    import numpy as np
    import pyvista as pv
    from PySide6.QtWidgets import QApplication
    from application_composition import build_default_main_window_dependencies
    from main_ui import GitterburgApp
    from services.region_project import generate_region_model, generate_region_project, replace_region_in_project_model
    from services.topology_models import TopologyRegion, MESH_ELEMENT_SIZE, MESH_AXIS_RESOLUTION, MESH_AUTOMATIC
    from ui_components.main_window_state import MainWindowInitialState
    from tools.capture_ui_screenshots import _grab_application_widget

    OUTPUT.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    GitterburgApp.check_for_updates_silent = lambda self: None
    GitterburgApp._schedule_left_panel_state_save = lambda self: None
    GitterburgApp._save_left_panel_state = lambda self: None
    window = GitterburgApp(build_default_main_window_dependencies(generate_region_model, generate_region_project,
                                                                 replace_region_in_project_model), MainWindowInitialState())
    window.resize(1360, 880)
    window.show()

    def settle(seconds=0.1):
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            app.processEvents()
            time.sleep(0.005)

    def wait():
        end = time.perf_counter() + 60
        while window.topology_workspace.busy and time.perf_counter() < end:
            settle(0.01)
        assert not window.topology_workspace.busy, "Topology operation timed out"
        settle()

    try:
        settle()
        window.switch_main_tab("topology")
        workspace, page = window.topology_workspace, window.topology_page
        workspace.import_path(str(ROOT / "TestPlate_1.STL"))
        wait()
        assert page.fields["resolution"].value() == 16
        source = workspace.source
        original_points = source.points.copy()
        page.mesh_mode.setCurrentIndex(page.mesh_mode.findData(MESH_ELEMENT_SIZE))
        page.fields["element_size"].setValue(0.5)
        assert page.fields["element_size"].isEnabled()
        assert not page.fields["resolution"].isEnabled()
        workspace.preview_mesh()
        wait()
        assert workspace.mesh_preview.mesh.n_cells == 3200
        assert workspace.mesh_preview.spacing == 0.5
        assert workspace.regions == [] and workspace.source is source
        assert workspace.viewport.actor.properties.GetEdgeVisibility()
        assert page.export_button.isEnabled() is False
        page.scroll.verticalScrollBar().setValue(0)
        settle()
        _grab_application_widget(window, window).save(str(OUTPUT / "mesh_default.png"))
        window.resize(1120, 700)
        settle()
        assert page.scroll.horizontalScrollBar().maximum() == 0
        _grab_application_widget(window, window).save(str(OUTPUT / "mesh_minimum.png"))
        window.resize(1360, 880)
        page.mesh_mode.setCurrentIndex(page.mesh_mode.findData(MESH_AXIS_RESOLUTION))
        assert workspace.mesh_preview is None
        workspace.preview_mesh()
        wait()
        assert "too coarse" in window.status.text()
        assert page.fields["resolution"].value() == 16
        page.fields["resolution"].setValue(40)
        workspace.preview_mesh()
        wait()
        assert workspace.mesh_preview.grid_shape == (4, 40, 20)
        page.mesh_mode.setCurrentIndex(page.mesh_mode.findData(MESH_AUTOMATIC))
        page.fields["resolution"].setValue(16)
        workspace.optimize()  # No regions: the error must replace the preparation text.
        wait()
        assert workspace.output is None
        assert "nonzero force" in window.status.text()
        assert window.status.text() == page.status.text()
        assert page.progress.format() == "Failed" and page.optimize_button.isEnabled()
        assert not page.stop_button.isEnabled()
        _grab_application_widget(window, window).save(str(OUTPUT / "visible_error.png"))
        error = window.status.text()
        point_id = int(np.argmin(np.linalg.norm(source.points - (2, 20, 10), axis=1)))
        workspace.regions = [TopologyRegion("Fixed", (0, 1, 0, 0.01, 0, 1)),
                             TopologyRegion("Force", (0, 1, 0, 1, 0, 1), selection="Point", point_ids=(point_id,))]
        workspace._refresh_regions()
        events = []
        original_progress = workspace._progress
        started = time.perf_counter()
        def capture_progress(percent, text, preview):
            events.append({"seconds": time.perf_counter() - started, "percent": percent, "stage": text})
            original_progress(percent, text, preview)
        workspace._progress = capture_progress
        workspace.optimize()
        wait()
        seconds = time.perf_counter() - started
        result = workspace.output
        assert result is not None, window.status.text()
        assert result.surface is not None, result.message
        assert result.converged
        assert page.progress.value() == 100 and page.progress.format() == "%p%"
        assert "Preparing solid grid" not in window.status.text()
        assert page.export_button.isEnabled()
        assert np.array_equal(source.points, original_points)
        assert page.fields["resolution"].value() == 16
        assert any("16 -> 20" in event["stage"] for event in events)
        result.surface.save(OUTPUT / "testplate_optimized.stl")
        assert pv.read(OUTPUT / "testplate_optimized.stl").clean().n_open_edges == 0
        window.set_camera_view("Iso")
        settle()
        _grab_application_widget(window, window).save(str(OUTPUT / "testplate_completed.png"))
        report = {"source": "TestPlate_1.STL", "seconds": seconds, "iterations": len(result.history),
                  "visible_error": error, "completed_message": result.message, "events": events}
        (OUTPUT / "verification.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        page.fields["element_size"].setValue(0.75)
        assert workspace.output is None and not page.export_button.isEnabled()
        assert len(workspace.regions) == 2 and workspace.source is source
        print(json.dumps({key: value for key, value in report.items() if key != "events"}))
    finally:
        window.close()
        settle()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
