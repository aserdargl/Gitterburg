"""Native appearance, project validation and persistence for SetUpMaker."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QPushButton, QStyleFactory

CONTROL_HEIGHT = 25
WINDOW_SIZE = (650, 560)
MINIMUM_SIZE = (550, 550)
REPO_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*/[A-Za-z0-9_][A-Za-z0-9_.-]*")
REQUIRED_PROJECT_FILES = ("build_setup.py", "Gitterburg.spec", "version.txt", ".venv/Scripts/python.exe")


def find_project_root() -> Path:
    """Locate the source checkout beside the tool or its distribution folder."""
    base = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    for candidate in (Path.cwd(), base, base.parent):
        if not validate_project(candidate):
            return candidate.resolve()
    return base.parent if getattr(sys, "frozen", False) else base


def python_executable(root: Path) -> str:
    return str(root / ".venv/Scripts/python.exe")


def read_version(root: Path) -> str:
    return (root / "version.txt").read_text(encoding="utf-8-sig").strip()


def validate_project(root: Path) -> list[str]:
    return [f"Eksik: {name}" for name in REQUIRED_PROJECT_FILES if not (root / name).is_file()]


def write_json(path: Path, value: dict) -> None:
    """Save settings atomically without truncating the previous values."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def configure_application(app: QApplication) -> None:
    """Match Datenburg's compact native Windows release tool."""
    app.setStyle(QStyleFactory.create("Windows"))
    app.setPalette(app.style().standardPalette())
    app.setFont(QFont("Segoe UI", 9))


def button(text: str, callback, width: int = 80, primary: bool = False) -> QPushButton:
    widget = QPushButton(text)
    widget.setObjectName("PrimaryButton" if primary else "ToolWarmButton")
    widget.setFixedSize(width, CONTROL_HEIGHT)
    widget.clicked.connect(callback)
    return widget


def start_build_process(command: list[str], root: Path) -> subprocess.Popen:
    """Preserve UTF-8 decoding for script-based build integrations."""
    return subprocess.Popen(command, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", bufsize=1)
