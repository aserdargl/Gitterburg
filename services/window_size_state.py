from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QByteArray, QObject, QEvent
from PySide6.QtWidgets import QWidget

from constants import (
    WINDOW_GEOMETRY_KEY_MAIN_WINDOW,
    WINDOW_GEOMETRY_STATE_FILE,
    WINDOW_GEOMETRY_STATE_KEY,
    WINDOW_GEOMETRY_STATE_VERSION,
)
from services.app_data_paths import app_data_file


class _WindowSizeStateController(QObject):
    """Persist normal geometry and maximized state per user and window."""

    def __init__(self, widget: QWidget, storage_key: str, state_file: Path | None = None):
        self.widget = widget
        self.storage_key = storage_key
        self.state_file = state_file or _state_file_path()
        super().__init__(widget)
        self._restore()

    def eventFilter(self, watched, event) -> bool:
        widget = getattr(self, "widget", None)
        if widget is None:
            return False
        if watched is not widget:
            return super().eventFilter(watched, event)
        if event.type() in {QEvent.Type.Move, QEvent.Type.Resize,
                            QEvent.Type.WindowStateChange, QEvent.Type.Close, QEvent.Type.Hide}:
            self._save_current()
        return super().eventFilter(watched, event)

    def _restore(self) -> None:
        state = _load_state(self.state_file)
        entry = state.get(WINDOW_GEOMETRY_STATE_KEY, {}).get(self.storage_key, {})
        geometry = entry.get("geometry") if isinstance(entry, dict) else None
        if isinstance(geometry, str) and self.widget.restoreGeometry(
            QByteArray.fromBase64(geometry.encode("ascii", errors="ignore"))
        ):
            # Qt restores normal bounds and adjusts for monitor/DPI changes.
            return
        width, height = _read_window_size(state, self.storage_key)
        if width <= 0 or height <= 0:
            return
        self.widget.resize(width, height)

    def _save_current(self) -> None:
        size = (self.widget.normalGeometry().size()
                if self.widget.isMaximized() or self.widget.isMinimized()
                else self.widget.size())
        width = int(size.width())
        height = int(size.height())
        if width <= 0 or height <= 0:
            return
        state = _load_state(self.state_file)
        state[WINDOW_GEOMETRY_STATE_KEY][self.storage_key] = {
            "width": width, "height": height,
            "geometry": bytes(self.widget.saveGeometry().toBase64()).decode("ascii"),
        }
        _save_state(state, self.state_file)


def bind_window_size_state(
    widget: QWidget,
    storage_key: str | None = None,
    state_file: Path | None = None,
) -> None:
    """Attach geometry persistence, including position and maximized state."""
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
    return app_data_file(WINDOW_GEOMETRY_STATE_FILE)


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
