from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QStandardPaths

from constants import (
    CUSTOM_EQUATION_EDITOR_HEIGHT_KEY,
    EQUATION_BOX_HEIGHT_KEY,
    EQUATION_BOX_STATE_FILE,
    EQUATION_TEXT_MIN_HEIGHT,
    EQUATION_TEXT_USER_MAX_HEIGHT,
)


def load_equation_box_height(
    state_file: Path | None = None,
    storage_key: str = EQUATION_BOX_HEIGHT_KEY,
) -> int | None:
    """Return the saved equation box height when it is valid."""
    raw_height = _load_state(state_file).get(storage_key)
    height = _normalized_height(raw_height)
    return height if height != EQUATION_TEXT_MIN_HEIGHT else None


def save_equation_box_height(
    height: int,
    state_file: Path | None = None,
    storage_key: str = EQUATION_BOX_HEIGHT_KEY,
) -> None:
    """Persist the user-selected equation box height."""
    path = state_file or _state_file_path()
    state = _load_state(path)
    state[storage_key] = _normalized_height(height)
    path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")


def load_custom_equation_editor_height(state_file: Path | None = None) -> int | None:
    """Return the saved height for editable custom equation fields."""
    return load_equation_box_height(state_file, CUSTOM_EQUATION_EDITOR_HEIGHT_KEY)


def save_custom_equation_editor_height(height: int, state_file: Path | None = None) -> None:
    """Persist the shared height for editable custom equation fields."""
    save_equation_box_height(height, state_file, CUSTOM_EQUATION_EDITOR_HEIGHT_KEY)


def _normalized_height(value: object) -> int:
    try:
        height = int(value)
    except (TypeError, ValueError):
        return EQUATION_TEXT_MIN_HEIGHT
    return max(EQUATION_TEXT_MIN_HEIGHT, min(EQUATION_TEXT_USER_MAX_HEIGHT, height))


def _load_state(state_file: Path | None = None) -> dict:
    path = state_file or _state_file_path()
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _state_file_path() -> Path:
    base_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    app_data_dir = Path(base_dir) if base_dir else Path.home() / ".gitterburg"
    app_data_dir.mkdir(parents=True, exist_ok=True)
    return app_data_dir / EQUATION_BOX_STATE_FILE
