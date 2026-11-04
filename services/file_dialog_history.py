from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import QFileDialog

from constants import (
    FILE_DIALOG_HISTORY_FILE,
    FILE_DIALOG_HISTORY_KEY,
    FILE_DIALOG_OPEN_HISTORY_KEY,
    FILE_DIALOG_SAVE_HISTORY_KEY,
)
from services.app_data_paths import app_data_file
from services.serial_settings_writer import settings_writer


def resolve_dialog_start_path(
    suggested_path: str = "",
    *,
    history_key: str = FILE_DIALOG_HISTORY_KEY,
    state_file: Path | None = None,
) -> str:
    """Build a dialog seed path from the last-used folder and a suggested value."""
    if suggested_path:
        suggested = Path(suggested_path)
        if str(suggested.parent) not in {"", "."}:
            return str(suggested)
        last_dir = get_last_file_directory(history_key=history_key, state_file=state_file)
        if last_dir:
            return str(Path(last_dir) / suggested.name)
        return str(suggested)
    return get_last_file_directory(history_key=history_key, state_file=state_file)


def get_last_file_directory(
    *,
    history_key: str = FILE_DIALOG_HISTORY_KEY,
    state_file: Path | None = None,
) -> str:
    """Return the saved last file directory, or empty string when unavailable."""
    state = _load_history(state_file)
    directory = state.get(history_key) or state.get(FILE_DIALOG_HISTORY_KEY)
    if isinstance(directory, str):
        return directory
    return ""


def remember_file_path(
    file_path: str,
    *,
    history_key: str = FILE_DIALOG_HISTORY_KEY,
    state_file: Path | None = None,
) -> None:
    """Store the selected file path's parent as the next start directory."""
    directory = Path(file_path).parent
    if str(directory) in {"", "."}:
        return
    state = _load_history(state_file)
    state[FILE_DIALOG_HISTORY_KEY] = str(directory)
    state[history_key] = str(directory)
    _save_history(state, state_file)


def get_open_file_name(
    parent: Any,
    title: str,
    suggested_path: str = "",
    filter_spec: str = "All Files (*.*)",
    *,
    options: Any | None = None,
    state_file: Path | None = None,
) -> str:
    """Show file-open dialog and remember used directory for future operations."""
    path, _ = QFileDialog.getOpenFileName(
        parent,
        title,
        resolve_dialog_start_path(suggested_path, history_key=FILE_DIALOG_OPEN_HISTORY_KEY, state_file=state_file),
        filter_spec,
        **_dialog_options(options),
    )
    remember_file_path(path, history_key=FILE_DIALOG_OPEN_HISTORY_KEY, state_file=state_file)
    return path


def get_open_file_names(
    parent: Any,
    title: str,
    suggested_path: str = "",
    filter_spec: str = "All Files (*.*)",
    *,
    options: Any | None = None,
    state_file: Path | None = None,
) -> list[str]:
    """Show multi-open dialog and remember the directory of selected files."""
    paths, _ = QFileDialog.getOpenFileNames(
        parent,
        title,
        resolve_dialog_start_path(suggested_path, history_key=FILE_DIALOG_OPEN_HISTORY_KEY, state_file=state_file),
        filter_spec,
        **_dialog_options(options),
    )
    if paths:
        remember_file_path(paths[0], history_key=FILE_DIALOG_OPEN_HISTORY_KEY, state_file=state_file)
    return paths


def get_save_file_name(
    parent: Any,
    title: str,
    suggested_path: str = "",
    filter_spec: str = "All Files (*.*)",
    *,
    options: Any | None = None,
    state_file: Path | None = None,
) -> str:
    """Show file-save dialog and remember used directory for future operations."""
    path, _ = QFileDialog.getSaveFileName(
        parent,
        title,
        resolve_dialog_start_path(suggested_path, history_key=FILE_DIALOG_SAVE_HISTORY_KEY, state_file=state_file),
        filter_spec,
        **_dialog_options(options),
    )
    remember_file_path(path, history_key=FILE_DIALOG_SAVE_HISTORY_KEY, state_file=state_file)
    return path


def get_save_file_name_with_filter(
    parent: Any,
    title: str,
    suggested_path: str = "",
    filter_spec: str = "All Files (*.*)",
    *,
    state_file: Path | None = None,
) -> tuple[str, str]:
    """Show a save dialog and return both the path and selected filter."""
    start = resolve_dialog_start_path(suggested_path, history_key=FILE_DIALOG_SAVE_HISTORY_KEY, state_file=state_file)
    path, selected_filter = QFileDialog.getSaveFileName(parent, title, start, filter_spec)
    remember_file_path(path, history_key=FILE_DIALOG_SAVE_HISTORY_KEY, state_file=state_file)
    return path, selected_filter


def _state_file_path() -> Path:
    return app_data_file(FILE_DIALOG_HISTORY_FILE)


def _load_history(state_file: Path | None = None) -> dict[str, str]:
    path = state_file or _state_file_path()
    pending = settings_writer.pending_snapshot(str(path))
    if pending is not None:
        return dict(pending)
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if isinstance(raw, dict):
        return raw
    return {}


def _dialog_options(options: Any | None) -> dict[str, Any]:
    if options is None:
        return {}
    return {"options": options}


def _save_history(history: dict[str, Any], state_file: Path | None = None) -> None:
    path = state_file or _state_file_path()
    def write(snapshot):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")

    settings_writer.submit(str(path), dict(history), write)
