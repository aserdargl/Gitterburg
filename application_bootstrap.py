from __future__ import annotations

import sys
from collections.abc import Callable, Sequence
from multiprocessing import freeze_support

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap, QSurfaceFormat
from PySide6.QtWidgets import QApplication, QMainWindow, QSplashScreen, QStyleFactory, QWidget

from ui_components.text_selection import install_text_selection

from branding import active_brand
from resources import brand_asset_path
from services.application_edition_constants import PUBLIC_RELEASE_CAD_MAIN_TAB_ID
from services.application_edition_policy import is_main_tab_available
from services.application_logging import configure_application_logging
from services.step_solid_export_constants import STEP_WORKER_FLAG
from services.startup_performance_log import (
    begin_startup_performance,
    finish_startup_performance,
    record_startup_step,
)


SPLASH_WIDTH = 820
SPLASH_HEIGHT = 447
SURFACE_DEPTH_BUFFER_SIZE = 24
SURFACE_STENCIL_BUFFER_SIZE = 8
SURFACE_SAMPLE_COUNT = 0
INTERPHASE_WORKER_FLAG = "--interphase-worker"
REGION_PROJECT_WORKER_FLAG = "--region-project-worker"
REGION_PROJECT_FLAG = "--region-project"
WORKER_FLAGS = (INTERPHASE_WORKER_FLAG, REGION_PROJECT_WORKER_FLAG, STEP_WORKER_FLAG)
WORKER_ARGUMENT_COUNT = 2
INVALID_WORKER_ARGUMENT_EXIT_CODE = 2


def run_application(arguments: Sequence[str], main_window_factory: Callable[[], QMainWindow], app_version: str) -> int:
    """Run the application entrypoint and return the process exit code."""
    configure_application_logging()
    begin_startup_performance()
    freeze_support()
    record_startup_step("freeze_support_completed")
    worker_exit_code = run_worker_command(arguments)
    if worker_exit_code is not None:
        finish_startup_performance("worker_command_completed")
        return worker_exit_code
    from services.work_directory import cleanup_orphaned_work_directories
    cleanup_orphaned_work_directories()
    app = build_application(arguments)
    record_startup_step("qt_application_created")
    region_project_path = find_option_value(arguments, REGION_PROJECT_FLAG)
    if not is_main_tab_available(PUBLIC_RELEASE_CAD_MAIN_TAB_ID):
        region_project_path = None
    return run_main_window(app, main_window_factory, app_version, region_project_path)


def run_main_window(
    app: QApplication,
    main_window_factory: Callable[[], QMainWindow],
    app_version: str,
    region_project_path: str | None = None,
) -> int:
    """Show the main window and return the Qt event loop exit code."""
    splash = show_splash_screen(app, app_version)
    record_startup_step("splash_presented")
    window = build_measured_main_window(main_window_factory)
    if region_project_path:
        window.open_region_studio_project(region_project_path)
    app.aboutToQuit.connect(window.texture_history.close)
    from ui_components.usage_tracking import attach_usage_tracking
    attach_usage_tracking(window, app_version)
    window.show()
    record_startup_step("main_window_shown")
    QTimer.singleShot(
        0,
        lambda: finish_startup_performance("first_event_loop_turn"),
    )
    if splash is not None:
        splash.finish(window)
    return app.exec()


def build_measured_main_window(
    main_window_factory: Callable[[], QMainWindow],
) -> QMainWindow:
    """Build the main window and persist startup failures."""
    try:
        return main_window_factory()
    except BaseException as error:
        finish_startup_performance("main_window_construction_failed", error)
        raise


def run_worker_command(arguments: Sequence[str]) -> int | None:
    """Run a worker command when the process arguments target one."""
    if has_missing_worker_arguments(arguments):
        return INVALID_WORKER_ARGUMENT_EXIT_CODE

    for flag in WORKER_FLAGS:
        worker_arguments = collect_worker_arguments(arguments, flag)
        if worker_arguments is not None:
            return _dispatch_worker(flag, worker_arguments)
    return None


def _dispatch_worker(flag: str, arguments: list[str]) -> int:
    if flag == STEP_WORKER_FLAG:
        from services.step_export_worker import main as worker_main
    elif flag == INTERPHASE_WORKER_FLAG:
        from services.region_project_interphase_worker import main as worker_main
    else:
        from services.region_project_worker import main as worker_main
    return worker_main(arguments)


def has_missing_worker_arguments(arguments: Sequence[str]) -> bool:
    """Return whether a worker flag is present without enough values."""
    for flag in WORKER_FLAGS:
        if flag in arguments and arguments.index(flag) + WORKER_ARGUMENT_COUNT >= len(arguments):
            return True
    return False


def collect_worker_arguments(arguments: Sequence[str], flag: str) -> list[str] | None:
    """Collect process arguments for a worker command flag."""
    if flag not in arguments:
        return None
    argument_index = arguments.index(flag)
    if argument_index + WORKER_ARGUMENT_COUNT >= len(arguments):
        return None
    return [
        arguments[0],
        arguments[argument_index + 1],
        arguments[argument_index + 2],
    ]


def build_application(arguments: Sequence[str]) -> QApplication:
    """Build the Qt application after applying process-level configuration."""
    configure_windows_taskbar_identity()
    configure_surface_format()
    from ui_components.plate_webgl_scheme import register_plate_scheme
    register_plate_scheme()
    app = QApplication(list(arguments))
    install_text_selection(app)
    app.setApplicationName(active_brand().display_name)
    app.setApplicationDisplayName(active_brand().display_name)
    _apply_classic_windows_style(app)
    from ui_components.desktop_button_appearance import install_desktop_button_appearance
    install_desktop_button_appearance(app)
    apply_application_icon(app)
    from ui_components.form_controls import install_form_control_sizing
    from ui_components.window_caption_service import install_window_captions
    install_window_captions(app)
    install_form_control_sizing(app)
    if sys.platform == "win32" and not getattr(sys, "frozen", False) and "__compiled__" not in globals():
        from pathlib import Path
        bridge = Path.home() / ".mysoftware/Library/Bindings/live.py"
        if (Path(__file__).parent / ".git").exists() and bridge.is_file() and "pytest" not in sys.modules:
            import runpy
            try:
                runpy.run_path(str(bridge))["install"](app, "Gitterburg")
            except Exception:
                import traceback
                traceback.print_exc()
    return app


def configure_windows_taskbar_identity() -> None:
    """Use the brand's taskbar icon even when launched through Python."""
    if sys.platform != "win32":
        return

    from ctypes import WinDLL, c_long, c_wchar_p

    set_app_id = WinDLL("shell32").SetCurrentProcessExplicitAppUserModelID
    set_app_id.argtypes = [c_wchar_p]
    set_app_id.restype = c_long
    result = set_app_id(f"Gitterburg.{active_brand().key}")
    if result != 0:
        import logging

        logging.getLogger(__name__).warning("Could not set taskbar application identity: %s", result)


def _apply_classic_windows_style(app: QApplication) -> None:
    """Prefer a classic Windows widget style when it is available on the platform."""
    style_names = {name.lower(): name for name in QStyleFactory.keys()}
    for name in ("windows", "windowsvista"):
        style_name = style_names.get(name)
        if style_name is None:
            continue
        app.setStyle(QStyleFactory.create(style_name))
        return


def configure_surface_format() -> None:
    """Configure the default Qt surface format before creating the application."""
    surface_format = QSurfaceFormat()
    surface_format.setDepthBufferSize(SURFACE_DEPTH_BUFFER_SIZE)
    surface_format.setStencilBufferSize(SURFACE_STENCIL_BUFFER_SIZE)
    surface_format.setSamples(SURFACE_SAMPLE_COUNT)
    QSurfaceFormat.setDefaultFormat(surface_format)


def apply_application_icon(app: QApplication) -> None:
    """Apply the application icon when the bundled icon exists."""
    icon_path = brand_asset_path(active_brand().icon_relative_path)
    if icon_path.exists():
        from ui_components.window_icon import square_window_icon

        app.setWindowIcon(square_window_icon(QIcon(str(icon_path))))


class StartupSplash(QSplashScreen):
    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Show:
            # QSplashScreen waits here for a window Qt maps after Show returns.
            return QWidget.event(self, event)
        return super().event(event)


def show_splash_screen(app: QApplication, app_version: str) -> QSplashScreen | None:
    """Create and show the splash screen when its asset is available."""
    from ui_components.app_bootstrap_components import build_splash_pixmap

    profile = active_brand()
    splash_path = brand_asset_path(profile.splash_relative_path)
    if not splash_path.exists():
        return None

    splash_pixmap = QPixmap(str(splash_path))
    if splash_pixmap.isNull():
        return None

    scaled = splash_pixmap.scaled(
        SPLASH_WIDTH,
        SPLASH_HEIGHT,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    splash = StartupSplash(
        build_splash_pixmap(scaled, app_version, profile.display_name),
    )
    splash.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    splash.show()
    app.processEvents()
    return splash


def find_option_value(arguments: Sequence[str], flag: str) -> str | None:
    """Return the value after a process flag when present."""
    if flag not in arguments:
        return None
    argument_index = arguments.index(flag)
    if argument_index + 1 >= len(arguments):
        return None
    return arguments[argument_index + 1]


def exit_with_application(arguments: Sequence[str], main_window_factory: Callable[[], QMainWindow], app_version: str) -> None:
    """Exit the process with the application entrypoint return code."""
    sys.exit(run_application(arguments, main_window_factory, app_version))
