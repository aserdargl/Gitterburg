from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QByteArray, QIODevice, QLockFile, QObject, QEvent, QSaveFile
from PySide6.QtWidgets import QSplitter, QWidget

from constants import (
    WINDOW_GEOMETRY_KEY_MAIN_WINDOW,
    WINDOW_GEOMETRY_STATE_FILE,
    WINDOW_GEOMETRY_STATE_KEY,
    WINDOW_GEOMETRY_STATE_VERSION,
)
from services.app_data_paths import app_data_file


class _WindowSizeStateController(QObject):
    """Persist normal geometry and maximized state per user and window."""

    def __init__(self, widget: QWidget, storage_key: str, state_file: Path | None = None,
                 splitter: QSplitter | None = None):
        self.widget = widget
        self.storage_key = storage_key
        self.state_file = state_file or _state_file_path()
        self.splitter = splitter
        super().__init__(widget)
        self._restore()
        if splitter is not None:
            splitter.splitterMoved.connect(self._save_current)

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
        if not isinstance(entry, dict):
            return
        splitter_state = entry.get("splitter")
        if self.splitter is not None and isinstance(splitter_state, str):
            self.splitter.restoreState(QByteArray.fromBase64(splitter_state.encode("ascii", errors="ignore")))
        geometry = entry.get("geometry")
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
        entry = {
            "width": width, "height": height,
            "geometry": bytes(self.widget.saveGeometry().toBase64()).decode("ascii"),
        }
        if self.splitter is not None:
            entry["splitter"] = bytes(self.splitter.saveState().toBase64()).decode("ascii")
        # CAD, Region Designer and the workbench can share this file across processes.
        lock = QLockFile(str(self.state_file) + ".lock")
        if not lock.tryLock(0):
            return
        try:
            state = _load_state(self.state_file)
            windows = state[WINDOW_GEOMETRY_STATE_KEY]
            if windows.get(self.storage_key) != entry:
                windows[self.storage_key] = entry
                _save_state(state, self.state_file)
        finally:
            lock.unlock()


def bind_window_size_state(
    widget: QWidget,
    storage_key: str | None = None,
    state_file: Path | None = None,
    *,
    splitter: QSplitter | None = None,
) -> None:
    """Attach geometry persistence, including position and maximized state."""
    if not isinstance(widget, QWidget):
        return
    if getattr(widget, "_window_size_state_controller", None) is not None:
        return
    resolved_key = _resolve_key(widget, storage_key)
    controller = _WindowSizeStateController(widget, resolved_key, state_file, splitter)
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
    payload = json.dumps(state, ensure_ascii=False).encode("utf-8")
    file = QSaveFile(str(path))
    if file.open(QIODevice.OpenModeFlag.WriteOnly):
        if file.write(payload) == len(payload):
            file.commit()
        else:
            file.cancelWriting()


def _read_window_size(state: dict, storage_key: str) -> tuple[int, int]:
    entry = state.get(WINDOW_GEOMETRY_STATE_KEY, {}).get(storage_key, {})
    if not isinstance(entry, dict):
        return 0, 0
    try:
        return int(entry.get("width", 0)), int(entry.get("height", 0))
    except (TypeError, ValueError, OverflowError):
        return 0, 0


def build_storage_key_for_main_window() -> str:
    """Return the storage key for the primary application window."""
    return WINDOW_GEOMETRY_KEY_MAIN_WINDOW
