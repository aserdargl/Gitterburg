"""Capture the isolated CAD prototype window for visual review."""

from __future__ import annotations

import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT))

from cad_workspace.launcher import SCREENSHOT_FLAG, SCREENSHOT_TAB_FLAG, run
from tools.capture_output import capture_output_path

DEFAULT_DESTINATION = capture_output_path("cad_prototype.png", "artifacts/ui_screenshots/cad_prototype.png")


def main() -> int:
    """Capture the prototype to a requested or default PNG path."""
    destination = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DESTINATION
    arguments = [sys.argv[0], SCREENSHOT_FLAG, str(destination)]
    if len(sys.argv) > 2:
        arguments.extend([SCREENSHOT_TAB_FLAG, sys.argv[2]])
    return run(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
