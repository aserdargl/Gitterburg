"""Coalesce viewport render requests on the Qt GUI thread."""
from dataclasses import dataclass
from collections.abc import Callable

from PySide6.QtCore import QCoreApplication, QThread, QTimer

FRAME_INTERVAL_MS = 16


@dataclass
class _RenderRequest:
    timer: QTimer
    callback: Callable


_pending: dict[int, _RenderRequest] = {}


def _schedule(window, callback, *, replace=False):
    app = QCoreApplication.instance()
    if app is None or QThread.currentThread() != app.thread():
        raise RuntimeError("Render requests belong to the GUI thread.")
    key = id(window)
    if key in _pending:
        if replace:
            _pending[key].callback = callback
        return
    timer = QTimer(app)
    timer.setSingleShot(True)
    request = _RenderRequest(timer, callback)

    def render():
        _pending.pop(key, None)
        timer.deleteLater()
        request.callback()

    timer.timeout.connect(render)
    _pending[key] = request
    timer.start(FRAME_INTERVAL_MS)


def request_render(window):
    """Schedule at most one render per window for the next frame."""
    _schedule(window, window.Render)


def request_plotter_render(plotter):
    """Coalesce plotter and native requests, preserving plotter render hooks."""
    window = getattr(plotter, "window", None)
    if window is None:
        # Partial hosts without a VTK window have no frame queue to share.
        plotter.render()
        return
    _schedule(window, plotter.render, replace=True)
