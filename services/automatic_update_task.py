"""Request the installer-owned update task without elevating the application."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from services.result import Result
from services.update_installation import UPDATE_SCRIPT_NAME, UPDATE_TASK_NAME


def request_automatic_update() -> Result[None]:
    """Wake the protected task; development runs never change installations."""
    if not getattr(sys, "frozen", False):
        return Result.fail("Automatic updates are available in installed builds.")
    if not (Path(sys.executable).parent / UPDATE_SCRIPT_NAME).is_file():
        return Result.fail("Install the latest setup once to enable automatic updates.")
    try:
        subprocess.Popen(
            ["schtasks.exe", "/Run", "/TN", UPDATE_TASK_NAME],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except OSError as error:
        return Result.fail(str(error))
    return Result.ok(None)
