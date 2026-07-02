from __future__ import annotations

import sys

from app_version import APP_VERSION
from application_bootstrap import exit_with_application


def build_main_window():
    """Build the main window after the splash screen is visible."""
    from main_ui import GitterburgApp, MainWindowInitialState, build_main_window_dependencies

    return GitterburgApp(build_main_window_dependencies(), MainWindowInitialState())


def main() -> None:
    """Run the Gitterburg desktop application."""
    exit_with_application(sys.argv, build_main_window, APP_VERSION)


if __name__ == "__main__":
    main()

