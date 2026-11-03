from __future__ import annotations

import sys

from app_version_fallback import APP_VERSION
from branding import active_brand, configure_brand_from_arguments


APPLICATION_ARGUMENTS = configure_brand_from_arguments(sys.argv)

from services.startup_performance_log import (
    begin_startup_performance,
    record_startup_step,
)


begin_startup_performance()

from application_bootstrap import exit_with_application

record_startup_step("application_bootstrap_imported")


def build_main_window():
    """Build the main window after the splash screen is visible."""
    record_startup_step("main_ui_import_started")
    from main_ui import GitterburgApp, MainWindowInitialState, build_main_window_dependencies

    record_startup_step("main_ui_imported")
    dependencies = build_main_window_dependencies()
    record_startup_step("main_window_dependencies_built")
    window = GitterburgApp(dependencies, MainWindowInitialState(), active_brand())
    record_startup_step("main_window_constructed")
    return window


def main() -> None:
    """Run the shared desktop application with the selected brand."""
    exit_with_application(APPLICATION_ARGUMENTS, build_main_window, APP_VERSION)


if __name__ == "__main__":
    main()
