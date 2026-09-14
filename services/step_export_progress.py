"""Append-only status exchange compatible with Windows file sharing."""

import json
from pathlib import Path

from services.step_solid_export_constants import STEP_WORKER_STATUS


def write_step_status(directory: Path, message: str, error: str = "") -> None:
    """Append one record; readers ignore its line until the newline is present."""
    record = json.dumps({"message": message, "error": error})
    with (directory / STEP_WORKER_STATUS).open("a", encoding="utf-8") as stream:
        stream.write(record + "\n")


def read_step_status(directory: Path) -> dict:
    """Read the most recent status, including before the worker starts."""
    path = directory / STEP_WORKER_STATUS
    lines = path.read_text(encoding="utf-8").split("\n")[:-1] if path.exists() else []
    return json.loads(lines[-1]) if lines else {}


def ignore_step_progress(message: str) -> None:
    """Accept progress when no observer is attached."""
