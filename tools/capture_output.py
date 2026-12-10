"""Resolve the Windows screenshot workspace and preserve portable defaults."""

import sys
from pathlib import Path

from tools.project_test_storage import WINDOWS_TEST_OUTPUT


WINDOWS_SCREENSHOT_OUTPUT = WINDOWS_TEST_OUTPUT / "ui_screenshots_x"


def capture_output_path(windows_name: str, portable_path: str | Path) -> Path:
    if sys.platform == "win32":
        return WINDOWS_SCREENSHOT_OUTPUT / windows_name
    return Path(portable_path)
