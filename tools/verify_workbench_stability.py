"""Verify stable workbench geometry and the single shared viewport."""

from __future__ import annotations

import json
import sys
import time
from math import dist
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAMERA_DRAG_X_PX = 80
CAMERA_DRAG_Y_PX = 45
CAMERA_POSITION_TOLERANCE = 1.0e-6
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _build_window(app):
    import main_ui
    from application_composition import build_default_main_window_dependencies
    from services.region_project import generate_region_model, generate_region_project, replace_region_in_project_model
    from ui_components.main_window_state import MainWindowInitialState

    main_ui.GitterburgApp.check_for_updates_silent = lambda self: None
    dependencies = build_default_main_window_dependencies(generate_region_model, generate_region_project, replace_region_in_project_model)
    return main_ui.GitterburgApp(dependencies, MainWindowInitialState())


def _geometry(window) -> tuple:
    return (
        tuple(window.content_splitter.sizes()),
        window.workbench_panel.size().toTuple(),
        window.left_panel.height(),
        window.stacked_widget.minimumHeight(),
        window.stacked_widget.maximumHeight(),
        window.status_frame.height(),
    )


def _sample(app, window, count: int) -> set[tuple]:
    samples = set()
    for _index in range(count):
        app.processEvents()
        samples.add(_geometry(window))
        time.sleep(0.01)
    return samples


def _wait_for_generation(app, window) -> set[tuple]:
    samples = set()
    while window.generation_lifecycle.has_active_thread():
        samples.update(_sample(app, window, 1))
    samples.update(_sample(app, window, 20))
    return samples


def _generate(window, app) -> tuple[object, set[tuple]]:
    window.run_generator("Normal", preview=True)
    samples = _wait_for_generation(app, window)
    return window.current_model, samples


def _verify_single_viewport(window, app) -> dict[str, object]:
    first_model, first_samples = _generate(window, app)
    plotter = window.plotter
    interactor = window.preview_interactor
    route = next(route for route in window.feature_workbench.routes if route.key == "tpms:Normal")
    window.feature_workbench.add_feature(route)
    window.inputs["Normal_thickness_control_mode"].setChecked(True)
    window.inputs["Normal_dens"].setText("45")
    second_model, second_samples = _generate(window, app)
    camera_drag_rotates = _camera_drag_rotates(app, window)
    lattice = next(route for route in window.feature_workbench.routes if route.key == "lattice:Normal")
    window.feature_workbench.add_feature(lattice)
    result = _single_view_result(window, plotter, interactor, first_model, second_model, first_samples, second_samples)
    result["camera_drag_rotates"] = camera_drag_rotates
    return result


def _camera_drag_rotates(app, window) -> bool:
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    widget = window.preview_vtk_widget
    start = QPoint(widget.width() // 2, widget.height() // 2)
    end = start + QPoint(CAMERA_DRAG_X_PX, CAMERA_DRAG_Y_PX)
    camera = window.plotter.renderer.GetActiveCamera()
    before = tuple(camera.GetPosition())
    QTest.mousePress(widget, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(widget, end)
    QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, pos=end)
    app.processEvents()
    return dist(before, tuple(camera.GetPosition())) > CAMERA_POSITION_TOLERANCE


def _single_view_result(
    window, plotter, interactor, first_model, second_model, first_samples: set[tuple], second_samples: set[tuple]
) -> dict[str, object]:
    return {
        "distinct_models": first_model is not second_model,
        "restored_first_model": window.current_model is first_model,
        "shared_plotter": window.plotter is plotter,
        "shared_interactor": window.preview_interactor is interactor,
        "actor": _actor_diagnostics(window),
        "has_view_tabs": hasattr(window, "feature_view_tab_bar"),
        "generation_geometry_stable": len(first_samples) == 1 and len(second_samples) == 1,
    }


def main() -> int:
    """Run the live workbench stability verification."""
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv)
    window = _prepare_verification(app)
    result = _collect_result(app, window)
    print(json.dumps(result, indent=2))
    window.close()
    return 0 if result["passed"] else 1


def _prepare_verification(app):
    window = _build_window(app)
    window._schedule_left_panel_state_save = lambda: None
    window.resize(1440, 1024)
    window.show()
    _sample(app, window, 50)
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    window.feature_workbench.reset_to_current_route()
    window.inputs["Normal_thickness_control_mode"].setChecked(True)
    window.inputs["Normal_dens"].setText("30")
    return window


def _collect_result(app, window) -> dict[str, object]:
    idle_states = _sample(app, window, 80)
    result = _verify_single_viewport(window, app)
    result["idle_geometry_states"] = len(idle_states)
    result["passed"] = _passed(result)
    return result


def _passed(result: dict[str, object]) -> bool:
    return bool(
        result["distinct_models"]
        and result["restored_first_model"]
        and result["shared_plotter"]
        and result["shared_interactor"]
        and result["camera_drag_rotates"]
        and result["actor"]["exists"]
        and not result["has_view_tabs"]
        and result["idle_geometry_states"] == 1
        and result["generation_geometry_stable"]
    )


def _actor_diagnostics(window) -> dict[str, object]:
    actor = window.current_mesh_actor
    plotter = window.plotter
    camera = plotter.renderer.GetActiveCamera() if plotter is not None else None
    return {
        "exists": actor is not None,
        "visible": bool(actor and actor.GetVisibility()),
        "bounds": tuple(actor.GetBounds()) if actor is not None else None,
        "parallel_scale": camera.GetParallelScale() if camera is not None else None,
    }


if __name__ == "__main__":
    raise SystemExit(main())
