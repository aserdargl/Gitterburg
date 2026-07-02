from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QStandardPaths

from constants import RESEARCH_VISIBILITY_STATE_FILE


def load_research_lattices_visible(state_file: Path | None = None) -> bool:
    """Return whether experimental research lattice choices are visible."""
    path = state_file or _state_file_path()
    if not path.exists():
        return False
    return _visible_from_state(_read_state(path))


def save_research_lattices_visible(
    visible: bool,
    state_file: Path | None = None,
) -> None:
    """Persist research-lattice visibility as one boolean setting."""
    path = state_file or _state_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    state = {"visible": bool(visible)}
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")


def _visible_from_state(raw: object) -> bool:
    if not isinstance(raw, dict):
        return False
    return bool(raw.get("visible", False))


def _read_state(path: Path) -> dict:
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    return state if isinstance(state, dict) else {}


def _state_file_path() -> Path:
    base_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    app_data_dir = Path(base_dir) if base_dir else Path.home() / ".gitterburg"
    return app_data_dir / RESEARCH_VISIBILITY_STATE_FILE

