"""Capture the Gitterburg hover, selection, and surface-placement workflow."""

from __future__ import annotations

import os
import sys
from math import dist
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WINDOW_WIDTH = 1360
WINDOW_HEIGHT = 880
SETTLE_SECONDS = 0.5
DEPTH_BUFFER_SIZE = 24
STENCIL_BUFFER_SIZE = 8
MULTISAMPLE_COUNT = 0
CAMERA_DRAG_X_PX = 80
CAMERA_DRAG_Y_PX = 45
CAMERA_POSITION_TOLERANCE = 1.0e-6

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.capture_output import capture_output_path

OUTPUT_DIRECTORY = capture_output_path(
    "surface_interaction_live_x", ROOT / "artifacts/ui_screenshots/surface_interaction_live"
)

def _window(app):
    import main_ui
    from PySide6.QtCore import Qt
    from ui_components.main_window_state import MainWindowInitialState

    main_ui.GitterburgApp.check_for_updates_silent = lambda self: None
    window = main_ui.GitterburgApp(_dependencies(), MainWindowInitialState())
    window.resize(WINDOW_WIDTH, WINDOW_HEIGHT)
    window.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    window.show()
    window.raise_()
    window.activateWindow()
    return window


def _dependencies():
    from application_composition import build_default_main_window_dependencies
    from services.region_project import generate_region_model, generate_region_project, replace_region_in_project_model

    return build_default_main_window_dependencies(
        generate_region_model, generate_region_project, replace_region_in_project_model,
    )


def _surface_display_position(window) -> tuple[int, int]:
    center = window.current_mesh.get_cell(0).center
    renderer = window.plotter.renderer
    renderer.SetWorldPoint(*center, 1.0)
    renderer.WorldToDisplay()
    x_position, y_position, _depth = renderer.GetDisplayPoint()
    return round(x_position), round(y_position)


def _save(window, name: str) -> None:
    from tools.capture_ui_screenshots import _grab_component

    OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    pixmap = _grab_component(window, "right_panel")
    if pixmap is None or not pixmap.save(str(OUTPUT_DIRECTORY / name), "PNG"):
        raise RuntimeError(f"Could not save {name}")


def _select_surface(app, window) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from tools.capture_ui_screenshots import _settle

    x_position, y_position = _surface_display_position(window)
    position = _surface_qt_position(window, x_position, y_position)
    window.surface_select_button.click()
    _validate_surface_pick(window, x_position, y_position)
    QTest.mouseMove(window.preview_vtk_widget, position)
    _settle(app, SETTLE_SECONDS)
    _save(window, "surface_hover.png")
    QTest.mouseClick(
        window.preview_vtk_widget,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.ControlModifier,
        position,
    )
    _settle(app, SETTLE_SECONDS)
    _assert_surface_selected(window)
    _save(window, "surface_selected.png")


def _assert_camera_drag(app, window) -> None:
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from tools.capture_ui_screenshots import _settle

    widget = window.preview_vtk_widget
    start = QPoint(widget.width() // 2, widget.height() // 2)
    end = start + QPoint(CAMERA_DRAG_X_PX, CAMERA_DRAG_Y_PX)
    camera = window.plotter.renderer.GetActiveCamera()
    before = tuple(camera.GetPosition())
    QTest.mousePress(widget, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(widget, end)
    QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, pos=end)
    _settle(app, SETTLE_SECONDS)
    if dist(before, tuple(camera.GetPosition())) <= CAMERA_POSITION_TOLERANCE:
        raise RuntimeError("Camera did not rotate after generated-object drag.")


def _surface_qt_position(window, x_position: int, y_position: int):
    from PySide6.QtCore import QPoint

    return QPoint(x_position, window.preview_vtk_widget.height() - y_position - 1)


def _validate_surface_pick(window, x_position: int, y_position: int) -> None:
    controller = window.surface_interaction_controller
    if controller._pick((x_position, y_position)) is None:
        raise RuntimeError(f"Viewport picker missed the generated Solid at {(x_position, y_position)}.")


def _assert_surface_selected(window) -> None:
    if window.selected_surface_reference is None:
        raise RuntimeError("The viewport click did not persist the hovered surface.")


def _add_attached_solid(app, window) -> None:
    from services.solid_primitive_constants import SOLID_CYLINDER
    from tools.capture_ui_screenshots import _settle

    window.feature_workbench.begin_solid(SOLID_CYLINDER)
    spec = window.feature_workbench.pending_solid_spec
    if spec is None or not spec.support_selected:
        raise RuntimeError("Selected surface was not transferred to the new Solid.")
    window.feature_workbench.apply_solid_properties(spec)
    _settle(app, SETTLE_SECONDS)
    _save(window, "surface_attached_solid.png")


def _clear_surface(app, window) -> None:
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from tools.capture_ui_screenshots import _settle

    QTest.mouseClick(window.preview_vtk_widget, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    _settle(app, SETTLE_SECONDS)
    if window.selected_surface_reference is not None:
        raise RuntimeError("An empty viewport click did not release the selected surface.")
    _save(window, "surface_cleared.png")


def _select_surface_direct(window) -> None:
    controller = window.surface_interaction_controller
    position = _surface_display_position(window)
    controller.pointer_press(position)
    controller.pointer_release(position, control_pressed=True)
    if window.selected_surface_reference is None:
        raise RuntimeError("Direct surface re-selection failed.")


def main() -> int:
    """Run the live Gitterburg surface-interaction capture."""
    from PySide6.QtWidgets import QApplication
    from services.solid_primitive_constants import SOLID_BOX, SOLID_SURFACE_XY
    from tools.capture_ui_screenshots import _settle

    os.environ.setdefault("QT_SCALE_FACTOR", "1")
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")
    _configure_surface_format()
    app = QApplication.instance() or QApplication([sys.argv[0], "--surface-capture"])
    window = _window(app)
    _run_capture(app, window, SOLID_BOX, SOLID_SURFACE_XY, _settle)
    window.close()
    return 0


def _configure_surface_format() -> None:
    from PySide6.QtGui import QSurfaceFormat

    surface_format = QSurfaceFormat()
    surface_format.setDepthBufferSize(DEPTH_BUFFER_SIZE)
    surface_format.setStencilBufferSize(STENCIL_BUFFER_SIZE)
    surface_format.setSamples(MULTISAMPLE_COUNT)
    QSurfaceFormat.setDefaultFormat(surface_format)


def _run_capture(app, window, solid_kind, surface, settle) -> None:
    settle(app, SETTLE_SECONDS)
    window.feature_workbench.add_solid(solid_kind, surface)
    settle(app, SETTLE_SECONDS)
    _assert_camera_drag(app, window)
    _save(window, "surface_base_solid.png")
    _select_surface(app, window)
    _clear_surface(app, window)
    _select_surface_direct(window)
    _add_attached_solid(app, window)


if __name__ == "__main__":
    raise SystemExit(main())
