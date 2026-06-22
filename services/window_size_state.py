from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QObject, QEvent, QStandardPaths
from PySide6.QtWidgets import QWidget

from constants import (
    WINDOW_GEOMETRY_KEY_MAIN_WINDOW,
    WINDOW_GEOMETRY_STATE_FILE,
    WINDOW_GEOMETRY_STATE_KEY,
    WINDOW_GEOMETRY_STATE_VERSION,
)


class _WindowSizeStateController(QObject):
    """Persists widget size updates to a local JSON state file."""

    def __init__(self, widget: QWidget, storage_key: str, state_file: Path | None = None):
        super().__init__(widget)
        self.widget = widget
        self.storage_key = storage_key
        self.state_file = state_file or _state_file_path()
        self._restore()

    def eventFilter(self, watched, event) -> bool:
        if watched is not self.widget:
            return super().eventFilter(watched, event)
        if event.type() in {QEvent.Type.Resize, QEvent.Type.Close, QEvent.Type.Hide}:
            self._save_current()
        return super().eventFilter(watched, event)

    def _restore(self) -> None:
        state = _load_state(self.state_file)
        width, height = _read_window_size(state, self.storage_key)
        if width <= 0 or height <= 0:
            return
        self.widget.resize(width, height)

    def _save_current(self) -> None:
        size = self.widget.size()
        width = int(size.width())
        height = int(size.height())
        if width <= 0 or height <= 0:
            return
        state = _load_state(self.state_file)
        state[WINDOW_GEOMETRY_STATE_KEY][self.storage_key] = {"width": width, "height": height}
        _save_state(state, self.state_file)


def bind_window_size_state(
    widget: QWidget,
    storage_key: str | None = None,
    state_file: Path | None = None,
) -> None:
    """Attach size persistence to a top-level window and restore last saved size."""
    if not isinstance(widget, QWidget):
        return
    if getattr(widget, "_window_size_state_controller", None) is not None:
        return
    resolved_key = _resolve_key(widget, storage_key)
    controller = _WindowSizeStateController(widget, resolved_key, state_file)
    widget.installEventFilter(controller)
    setattr(widget, "_window_size_state_controller", controller)


def _resolve_key(widget: QWidget, storage_key: str | None) -> str:
    if storage_key:
        return storage_key
    if widget.objectName():
        return widget.objectName()
    return widget.__class__.__name__


def _state_file_path() -> Path:
    base_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    if not base_dir:
        base_dir = str(Path.home() / ".gitterburg")
    app_data_dir = Path(base_dir)
    app_data_dir.mkdir(parents=True, exist_ok=True)
    return app_data_dir / WINDOW_GEOMETRY_STATE_FILE


def _default_state() -> dict:
    return {
        "version": WINDOW_GEOMETRY_STATE_VERSION,
        WINDOW_GEOMETRY_STATE_KEY: {},
    }


def _load_state(path: Path) -> dict:
    if not path.exists():
        return _default_state()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _default_state()
    if not isinstance(raw, dict):
        return _default_state()
    state = dict(raw)
    if not isinstance(state.get("version"), int):
        state["version"] = WINDOW_GEOMETRY_STATE_VERSION
    windows = state.get(WINDOW_GEOMETRY_STATE_KEY)
    if not isinstance(windows, dict):
        state[WINDOW_GEOMETRY_STATE_KEY] = {}
    return state


def _save_state(state: dict, path: Path) -> None:
    path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")


def _read_window_size(state: dict, storage_key: str) -> tuple[int, int]:
    entry = state.get(WINDOW_GEOMETRY_STATE_KEY, {}).get(storage_key, {})
    if not isinstance(entry, dict):
        return 0, 0
    width = int(entry.get("width", 0))
    height = int(entry.get("height", 0))
    return width, height


def build_storage_key_for_main_window() -> str:
    """Return the storage key for the primary application window."""
    return WINDOW_GEOMETRY_KEY_MAIN_WINDOW
