"""Qt worker for filesystem-bound background tasks."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QObject, QRunnable, pyqtSignal as Signal, pyqtSlot as Slot
from threading import Event

from services.advanced_brick_apply_log import log_advanced_brick_apply
from services.task_cancellation import TaskCancelledError


class BackgroundTaskWorker(QObject):
    """Run one non-UI task outside the application's event thread."""

    finished = Signal(str, object)
    failed = Signal(str, str)
    cancelled = Signal(str)
    progress = Signal(str, str)

    def __init__(self, task_id: str, task: Callable, cancellable: bool = False, reports_progress: bool = False) -> None:
        super().__init__()
        self._task_id = task_id
        self._task = task
        self._cancellable = cancellable
        self._reports_progress = reports_progress
        self._cancel_requested = False
        self._outcome: tuple[bool, object] | None = None

    def request_cancel(self) -> None:
        """Request cooperative cancellation from the main-window thread."""
        self._cancel_requested = True

    def is_cancel_requested(self) -> bool:
        """Return whether the worker should stop at its next safe checkpoint."""
        return self._cancel_requested

    def task_outcome(self) -> tuple[bool, object] | None:
        """Return the final result only after the worker has stopped running."""
        return self._outcome

    @Slot()
    def run(self) -> None:
        """Execute the task and return its result through Qt signals."""
        try:
            self._log_bake_event("worker started")
            result = self._execute_task()
            self._finish_successfully(result)
        except TaskCancelledError:
            self._finish_cancelled()
        except Exception as exc:
            self._finish_failed(str(exc))

    def _finish_successfully(self, result) -> None:
        self._outcome = (True, result)
        self._log_bake_event("worker finished")
        self.finished.emit(self._task_id, result)

    def _finish_cancelled(self) -> None:
        self._outcome = (False, None)
        self._log_bake_event("worker cancelled")
        self.cancelled.emit(self._task_id)

    def _finish_failed(self, reason: str) -> None:
        self._outcome = (False, reason)
        self._log_bake_event("worker failed: %s", reason)
        self.failed.emit(self._task_id, reason)

    def _execute_task(self):
        if self._reports_progress:
            return self._task(self.is_cancel_requested, self._report_progress)
        return self._task(self.is_cancel_requested) if self._cancellable else self._task()

    def _report_progress(self, message: str) -> None:
        self.progress.emit(self._task_id, message)

    def _log_bake_event(self, message: str, *args) -> None:
        """Log only the advanced brick apply task to avoid unrelated task noise."""
        if self._task_id == "advanced-brick-apply":
            log_advanced_brick_apply(message, *args)


class BackgroundTaskHandle:
    """Track runnable completion without owning a disposable native thread."""

    def __init__(self, worker):
        self.worker = worker
        self.completed = Event()

    def isFinished(self):
        return self.completed.is_set()

    def deleteLater(self):
        """Compatibility with the original task registry's lifecycle hook."""

    def quit(self):
        self.worker.request_cancel()

    def wait(self, milliseconds):
        return self.completed.wait(milliseconds / 1000)


class BackgroundTaskRunnable(QRunnable):
    """Execute the existing worker on a bounded, reusable Qt pool thread."""

    def __init__(self, handle, completion_relay, completion):
        super().__init__()
        self._handle = handle
        self._relay = completion_relay
        self._completion = completion

    def run(self):
        self._handle.worker.run()
        self._handle.completed.set()
        self._relay.completed.emit(self._completion)
