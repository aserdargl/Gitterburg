from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PySide6.QtCore import QDir, QEvent, QFileInfo, QObject, Qt
from PySide6.QtWidgets import QAbstractButton, QApplication, QDialog, QFileDialog, QLineEdit, QWidget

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
    launcher=None,
) -> str:
    """Show file-open dialog and remember used directory for future operations."""
    start = resolve_dialog_start_path(suggested_path, history_key=FILE_DIALOG_OPEN_HISTORY_KEY, state_file=state_file)
    path = _pick_file_name(parent, title, start, filter_spec, options, launcher, save=False)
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
    launcher=None,
) -> str:
    """Show file-save dialog and remember used directory for future operations."""
    start = resolve_dialog_start_path(suggested_path, history_key=FILE_DIALOG_SAVE_HISTORY_KEY, state_file=state_file)
    path = _pick_file_name(parent, title, start, filter_spec, options, launcher, save=True)
    remember_file_path(path, history_key=FILE_DIALOG_SAVE_HISTORY_KEY, state_file=state_file)
    return path


def _pick_file_name(parent, title, start, file_filter, options, launcher, *, save):
    icon = launcher.icon() if launcher is not None else None
    if icon is None or icon.isNull():
        pick = QFileDialog.getSaveFileName if save else QFileDialog.getOpenFileName
        path, _ = pick(parent, title, start, file_filter, **_dialog_options(options))
        return path

    dialog = QFileDialog(parent, title, start, file_filter)
    dialog.setOptions((options or QFileDialog.Option(0)) | QFileDialog.Option.DontUseNativeDialog)
    dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave if save else QFileDialog.AcceptMode.AcceptOpen)
    dialog.setFileMode(QFileDialog.FileMode.AnyFile if save else QFileDialog.FileMode.ExistingFile)
    dialog.setWindowIcon(icon)
    try:
        files = dialog.selectedFiles() if dialog.exec() == QDialog.DialogCode.Accepted else []
        return files[0] if files else ""
    finally:
        dialog.deleteLater()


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


class FilePickerNavigation(QObject):
    """Keep visited locations and route mouse side buttons to the Qt history."""

    def __init__(self, dialog):
        super().__init__(dialog)
        self._key = f"visited/{dialog.acceptMode().name}/{dialog.fileMode().name}/{dialog.windowTitle()}"
        self._buttons = {
            Qt.MouseButton.BackButton: dialog.findChild(QAbstractButton, "backButton"),
            Qt.MouseButton.ForwardButton: dialog.findChild(QAbstractButton, "forwardButton"),
        }
        saved = _load_history().get(self._key)
        if isinstance(saved, str) and saved and QDir(saved).exists() and saved != dialog.directory().absolutePath():
            field = dialog.findChild(QLineEdit, "fileNameEdit")
            save = dialog.acceptMode() == QFileDialog.AcceptMode.AcceptSave
            name = QFileInfo(field.text()).fileName() if save and field is not None else ""
            dialog.setDirectory(saved)
            if name:
                dialog.selectFile(name)
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, watched, event):
        kind = event.type()
        dialog = self.parent()
        if kind == QEvent.Type.Hide and watched is dialog and not event.spontaneous():
            directory = dialog.directory()
            if dialog.fileMode() == QFileDialog.FileMode.Directory and dialog.result() == QDialog.DialogCode.Accepted:
                files = dialog.selectedFiles()
                if files:
                    directory = QDir(files[0])
            if directory.exists():
                history = _load_history()
                history[self._key] = directory.absolutePath()
                _save_history(history)
        if kind not in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick):
            return False
        if not isinstance(watched, QWidget) or watched.window() is not dialog:
            return False
        action = self._buttons.get(event.button())
        if action is None:
            return False
        if kind == QEvent.Type.MouseButtonRelease and action.isEnabled():
            action.click()
        event.accept()
        return True
