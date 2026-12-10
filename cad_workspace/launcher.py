"""Application launcher for the isolated CAD prototype."""

from __future__ import annotations

from pathlib import Path
from sys import argv
from threading import Thread

from PySide6.QtCore import QTimer
from PySide6.QtGui import QSurfaceFormat
from PySide6.QtWidgets import QApplication, QStyleFactory

from core.acceleration_settings import set_rust_acceleration_enabled
from core.rust_backend import RustGridBackend

from .cad_kernel import CadKernel
from .cad_export_service import CadExportService
from .cad_mesh_preparation import CadMeshPreparationService
from .cad_main_window import CadMainWindow
from .cad_recompute_service import CadRecomputeService
from .ocp_cad_kernel import OcpCadKernel
from .constants import APP_NAME
from .document import CadDocument

SCREENSHOT_FLAG = "--screenshot"
SCREENSHOT_TAB_FLAG = "--screenshot-tab"
SMOKE_TEST_FLAG = "--smoke-test"
CAPTURE_DELAY_MS = 1200
SMOKE_TEST_DELAY_MS = 250
CADQUERY_WARMUP_DELAY_MS = 500


def run(arguments: list[str] | None = None) -> int:
    """Run the isolated CAD prototype and return its exit code."""
    values = list(arguments or argv)
    _configure_surface_format()
    app = _application(values)
    modeling_service = OcpCadKernel()
    window = _build_window(modeling_service)
    window.show()
    _schedule_modeling_warmup(modeling_service, values)
    _schedule_automated_exit(app, window, values)
    return app.exec()


def _build_window(modeling_service: CadKernel) -> CadMainWindow:
    set_rust_acceleration_enabled(True)
    mesh_preparer = CadMeshPreparationService(RustGridBackend())
    recompute_service = CadRecomputeService(modeling_service)
    export_service = CadExportService(modeling_service)
    return CadMainWindow(CadDocument(), modeling_service, mesh_preparer, recompute_service, export_service)


def _schedule_modeling_warmup(service: CadKernel, arguments: list[str]) -> None:
    if SMOKE_TEST_FLAG in arguments or SCREENSHOT_FLAG in arguments:
        return
    def callback() -> None:
        Thread(target=service.warmup, daemon=True).start()

    QTimer.singleShot(CADQUERY_WARMUP_DELAY_MS, callback)


def _application(arguments: list[str]) -> QApplication:
    from ui_components.desktop_button_appearance import install_desktop_button_appearance
    from ui_components.form_controls import install_form_control_sizing
    from ui_components.window_caption_service import install_window_captions

    app = QApplication(arguments)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    styles = {name.lower(): name for name in QStyleFactory.keys()}
    if "windowsvista" in styles:
        app.setStyle(QStyleFactory.create(styles["windowsvista"]))
    install_desktop_button_appearance(app)
    install_window_captions(app)
    install_form_control_sizing(app)
    return app


def _configure_surface_format() -> None:
    surface = QSurfaceFormat()
    surface.setDepthBufferSize(24)
    surface.setStencilBufferSize(8)
    surface.setSamples(0)
    QSurfaceFormat.setDefaultFormat(surface)


def _schedule_automated_exit(app: QApplication, window: CadMainWindow, arguments: list[str]) -> None:
    screenshot = _option_value(arguments, SCREENSHOT_FLAG)
    if screenshot is not None:
        _select_screenshot_tab(window, _option_value(arguments, SCREENSHOT_TAB_FLAG))
        QTimer.singleShot(CAPTURE_DELAY_MS, lambda: _capture_and_quit(app, window, screenshot))
    elif SMOKE_TEST_FLAG in arguments:
        QTimer.singleShot(SMOKE_TEST_DELAY_MS, app.quit)


def _capture_and_quit(app: QApplication, window: CadMainWindow, destination: str) -> None:
    path = Path(destination).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    screen = app.primaryScreen()
    screen.grabWindow(int(window.winId())).save(str(path), "PNG")
    app.quit()


def _select_screenshot_tab(window: CadMainWindow, tab_name: str | None) -> None:
    if tab_name is None:
        return
    index = window.ribbon._tab_indices.get(tab_name)
    if index is not None:
        window.ribbon.setCurrentIndex(index)


def _option_value(arguments: list[str], flag: str) -> str | None:
    if flag not in arguments:
        return None
    index = arguments.index(flag)
    return arguments[index + 1] if index + 1 < len(arguments) else None
