"""Native appearance, project validation and persistence for SetUpMaker."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QLineEdit, QPushButton, QSizePolicy, QStyleFactory, QVBoxLayout


from resources import image_asset_path


STYLE = """
QMainWindow[setupMaker="true"], QMainWindow[setupMaker="true"] QWidget#setupSurface { background: #F5F5F3; }
QFrame[setupCard="true"] { background: #FCFCFB; border: 1px solid #D5DBE2; border-radius: 7px; }
QLabel[setupSection="true"] {
    background: #E5ECF4; border: 1px solid #D5DBE2; border-radius: 5px;
    color: #0F172A; font-size: 13px; padding: 0 7px;
}
QLabel[setupField="true"] { color: #475569; font-size: 11px; }
QLineEdit[setupInput="true"], QPlainTextEdit#setupNotes {
    background: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1;
    font-size: 11px; selection-color: #0F172A; selection-background-color: #BFDBFE;
}
QLineEdit[setupInput="true"] { border-radius: 4px; padding: 0 3px; }
QPlainTextEdit#setupNotes { border-radius: 5px; padding: 3px; }
QLineEdit[setupInput="true"]:hover { border-color: #93C5FD; }
QLineEdit[setupInput="true"]:focus, QPlainTextEdit#setupNotes:focus { border-color: #3B82F6; }
QLineEdit[setupInput="true"]:disabled, QPlainTextEdit#setupNotes:disabled {
    background: #F1F5F9; color: #64748B; border-color: #CBD5E1;
}
QPlainTextEdit#setupLog {
    background: white; color: #0F172A; border: 1px solid #CBD5E1; border-radius: 4px;
    selection-color: #0F172A; selection-background-color: #C7DFFE;
}
QPlainTextEdit#setupLog:focus { border-color: #2563EB; }

QSpinBox[setupNumber="true"] {
    background: #E5E7EB;
    border: 1px solid #9CA3AF;
    border-radius: 5px;
    color: #111827;
    font-size: 11px;
    padding: 0px;
    selection-background-color: #BFDBFE;
    selection-color: #0F172A;
}
QSpinBox[setupNumber="true"] QLineEdit {
    padding: 0px;
    margin: 0px;
}
QSpinBox[setupNumber="true"]:hover {
    background: #ECEFF1;
    border-color: #6B7280;
}
QSpinBox[setupNumber="true"]:focus {
    background: #F8FAFC;
    border-color: #2563EB;
}
QSpinBox[setupNumber="true"]::up-button,
QSpinBox[setupNumber="true"]::down-button {
    subcontrol-origin: padding;
    width: 16px;
    right: 2px;
    border: none;
    border-radius: 4px;
    background: transparent;
    margin: 0;
    padding: 0px;
}
QSpinBox[setupNumber="true"]::up-button {
    subcontrol-position: top right;
    top: 1px;
    height: 11px;
}
QSpinBox[setupNumber="true"]::down-button {
    subcontrol-position: bottom right;
    bottom: 1px;
    height: 11px;
}
QSpinBox[setupNumber="true"]::up-arrow {
    width: 8px;
    height: 8px;
    image: url("@UP@");
}
QSpinBox[setupNumber="true"]::down-arrow {
    width: 8px;
    height: 8px;
    image: url("@DOWN@");
}
QSpinBox[setupNumber="true"]::up-button:hover,
QSpinBox[setupNumber="true"]::down-button:hover {
    background: rgba(37, 99, 235, 0.10);
}
QSpinBox[setupNumber="true"]::up-button:pressed,
QSpinBox[setupNumber="true"]::down-button:pressed {
    background: rgba(37, 99, 235, 0.18);
}
QSpinBox[setupNumber="true"]:disabled { background: #E5E7EB; color: #64748B; border-color: #9CA3AF; }
QSpinBox[setupNumber="true"]::up-button:disabled,
QSpinBox[setupNumber="true"]::down-button:disabled { background: transparent; }
QProgressBar#setupProgress {
    border: 1px solid #CBD5E1; border-radius: 4px; background: white; color: #0F172A; text-align: center;
}
QProgressBar#setupProgress::chunk { background: #BFDBFE; border-radius: 3px; }
QPushButton[setupButton="true"] {
    background: #F1F5F9; color: #0F172A; border: 1px solid #A6B8CA; border-radius: 4px;
}
QPushButton[setupButton="true"][setupPrimary="true"] { background: #285EA6; color: white; border-color: #285EA6; }
QPushButton[setupButton="true"]:hover { border-color: #2563EB; }
QPushButton[setupButton="true"][setupPrimary="true"]:hover { background: #3170BD; }
QPushButton[setupButton="true"]:focus { border: 1px solid #2563EB; }
QPushButton[setupButton="true"][setupPrimary="true"]:focus { border: 1px solid #BFDBFE; }
QPushButton[setupButton="true"]:pressed { background: #DFE8F3; }
QPushButton[setupButton="true"][setupPrimary="true"]:pressed { background: #204D89; }
QPushButton[setupButton="true"]:disabled { background: #F1F5F9; color: #64748B; border-color: #CBD5E1; }
""".replace("@UP@", image_asset_path("spin-up-blue.svg").as_posix()).replace(
    "@DOWN@", image_asset_path("spin-down-blue.svg").as_posix()
)

CONTROL_HEIGHT = 25
WINDOW_SIZE = (650, 570)
MINIMUM_SIZE = (440, 550)
AFFIX_WIDTH = 95
STEPPER_WIDTH = 62
TARGET_WIDTH = 230


def section(parent, title):
    card = QFrame()
    card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    card.setProperty("setupCard", True)
    layout = QVBoxLayout(card)
    layout.setContentsMargins(7, 6, 7, 6)
    layout.setSpacing(4)
    header = QLabel(title)
    header.setProperty("setupSection", True)
    header.setFixedHeight(CONTROL_HEIGHT)
    layout.addWidget(header)
    parent.addWidget(card)
    return layout


def field(name, text=""):
    control = QLineEdit(text)
    control.setAccessibleName(name)
    control.setProperty("setupInput", True)
    control.setFixedHeight(CONTROL_HEIGHT)
    return control


def label(text, buddy=None):
    control = QLabel(text)
    control.setProperty("setupField", True)
    if buddy is not None:
        control.setBuddy(buddy)
    return control


def button(text, callback, width=92, primary=False):
    control = QPushButton(text)
    control.setAutoDefault(False)
    control.setFixedSize(width, CONTROL_HEIGHT)
    control.setProperty("setupButton", True)
    control.setProperty("setupPrimary", primary)
    control.clicked.connect(callback)
    return control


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
    """Use consistent native font metrics for the release tool."""
    app.setStyle(QStyleFactory.create("Windows"))
    app.setPalette(app.style().standardPalette())
    app.setFont(QFont("Segoe UI", 9))


def start_build_process(command: list[str], root: Path) -> subprocess.Popen:
    """Preserve UTF-8 decoding for script-based build integrations."""
    return subprocess.Popen(command, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", bufsize=1)
