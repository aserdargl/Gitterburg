"""Cancellable background import and topology solver jobs."""
from threading import Event

from PyQt6.QtCore import QThread, pyqtSignal as Signal

from services.result import Result


class TopologyWorker(QThread):
    """Own one immutable request and keep CAD parsing/solving off the UI thread."""

    progress = Signal(int, str, object)
    completed = Signal(object)

    def __init__(self, operation, parent=None):
        super().__init__(parent)
        self._operation = operation
        self._cancelled = Event()

    def cancel(self):
        """Request cooperative cancellation without terminating native code."""
        self._cancelled.set()

    def run(self):
        """Translate worker-boundary errors into explicit results."""
        try:
            result = self._operation(self.progress.emit, self._cancelled.is_set)
            if self._cancelled.is_set():
                result = Result.fail("Topology operation cancelled.")
        except Exception as exc:
            result = Result.fail(str(exc))
        self.completed.emit(result)
