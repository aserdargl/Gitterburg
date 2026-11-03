"""Main-window orchestration for non-blocking export tasks."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QThread, Slot

from services.advanced_brick_apply_log import log_advanced_brick_apply
from services.background_task_worker import BackgroundTaskWorker
from ui_components.background_task_progress_relay import BackgroundTaskProgressRelay


if TYPE_CHECKING:
    from ui_components.background_task_host import BackgroundTaskHost


class BackgroundTaskMixin:
    """Own background task lifecycles without blocking the main window."""

    def _init_background_task_state(self) -> None:
        """Initialize the task registry before the UI is built."""
        self._background_tasks: dict[str, tuple[QThread, BackgroundTaskWorker, tuple, Callable, Callable | None]] = {}
        self._background_progress_relay = BackgroundTaskProgressRelay(self._handle_background_progress, self)

    def _start_background_task(
        self,
        task_id: str,
        status: str,
        task: Callable[[], object],
        on_success: Callable[[object], None],
        on_failure: Callable[[str], None] | None = None,
        busy_widgets: tuple = (),
        cancellable: bool = False,
        reports_progress: bool = False,
    ) -> bool:
        """Start one task and keep the window responsive until it completes."""
        if task_id in self._background_tasks:
            self.status.setText(f"{status} Already running.")
            return False
        self._launch_background_task(task_id, status, task, on_success, on_failure, busy_widgets, cancellable, reports_progress)
        return True

    def _launch_background_task(
        self, task_id: str, status: str, task: Callable[[], object], on_success: Callable[[object], None],
        on_failure: Callable[[str], None] | None, busy_widgets: tuple, cancellable: bool, reports_progress: bool = False,
    ) -> None:
        """Create and start the worker objects for one registered task."""
        self._set_background_task_widgets(busy_widgets, False)
        self.status.setText(status)
        self._show_background_task_progress()
        thread = QThread(self)
        worker = BackgroundTaskWorker(task_id, task, cancellable, reports_progress)
        self._background_tasks[task_id] = (thread, worker, busy_widgets, on_success, on_failure)
        worker.moveToThread(thread)
        self._connect_background_task(thread, worker)
        thread.start()

    def _connect_background_task(self, thread: QThread, worker: BackgroundTaskWorker) -> None:
        """Wire a task worker lifecycle without direct UI calls from its thread."""
        thread.started.connect(worker.run)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        worker.cancelled.connect(thread.quit)
        worker.progress.connect(self._background_progress_relay.deliver, Qt.ConnectionType.QueuedConnection)
        thread.finished.connect(self._finish_background_task)

    @Slot(str, str)
    def _handle_background_progress(self: BackgroundTaskHost, task_id: str, message: str) -> None:
        """Display worker progress on the UI thread while its task is active."""
        state = self._background_tasks.get(task_id)
        if state is not None and not state[1].is_cancel_requested():
            self.status.setText(message)

    @Slot()
    def _finish_background_task(self) -> None:
        """Deliver the worker-owned result only after its Qt thread has stopped."""
        task_ids = tuple(
            task_id for task_id, state in self._background_tasks.items() if state[0].isFinished()
        )
        for task_id in task_ids:
            self._deliver_finished_background_task(task_id)

    def _deliver_finished_background_task(self, task_id: str) -> None:
        """Deliver one completed task without relying on Qt sender identity."""
        task_state = self._background_tasks.pop(task_id, None)
        if task_state is None:
            return
        task_thread, worker, busy_widgets, on_success, on_failure = task_state
        outcome = worker.task_outcome()
        self._log_finished_background_task(task_id, outcome)
        self._set_background_task_widgets(busy_widgets, True)
        self._hide_background_task_progress()
        task_thread.deleteLater()
        if outcome is None:
            self.status.setText("Operation ended without a result.")
            return
        succeeded, result = outcome
        if succeeded:
            on_success(result)
        elif result is None:
            self.status.setText("Operation stopped.")
        elif on_failure is not None:
            on_failure(str(result))

    def _log_finished_background_task(self, task_id: str, outcome: object) -> None:
        """Record advanced brick apply result handoff diagnostics only."""
        if task_id == "advanced-brick-apply":
            log_advanced_brick_apply("GUI received completed worker outcome: %s", outcome is not None)

    def cancel_active_background_tasks(self: BackgroundTaskHost) -> bool:
        """Request cancellation of every cooperative background task."""
        workers = tuple(state[1] for state in self._background_tasks.values())
        if not workers:
            return False
        for worker in workers:
            worker.request_cancel()
        self.status.setText("Stopping active operation...")
        return True

    def _set_background_task_widgets(self, widgets: tuple, enabled: bool) -> None:
        """Enable or disable only controls tied to the active task."""
        for widget in widgets:
            if widget is not None:
                widget.setEnabled(enabled)

    def _show_background_task_progress(self: BackgroundTaskHost) -> None:
        """Show indeterminate task feedback without blocking input."""
        lifecycle = getattr(self, "generation_lifecycle", None)
        if hasattr(self, "spinner") and (lifecycle is None or not lifecycle.has_active_thread()):
            self.spinner.setRange(0, 0)
            self.spinner.show()

    def _hide_background_task_progress(self: BackgroundTaskHost) -> None:
        """Hide task feedback after the final background task finishes."""
        if self._background_tasks or not hasattr(self, "spinner"):
            return
        self.spinner.setRange(0, 100)
        self.spinner.setValue(0)
        self.spinner.hide()
