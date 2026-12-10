"""Main-window orchestration for non-blocking export tasks."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QThread, QThreadPool, QTimer, QCoreApplication, Slot
from weakref import WeakMethod

from services.advanced_brick_apply_log import log_advanced_brick_apply
from services.background_task_worker import BackgroundTaskHandle, BackgroundTaskRunnable, BackgroundTaskWorker
from services.task_cancellation import TaskCancelledError
from services.serial_settings_writer import settings_writer
from services.qt_thread_retention import has_retained_threads
from ui_components.background_task_progress_relay import BackgroundTaskCompletionRelay, BackgroundTaskProgressRelay


if TYPE_CHECKING:
    from ui_components.background_task_host import BackgroundTaskHost


_RUNNING_TASKS = {}
_BACKGROUND_POOL = None
_COMPLETION_RELAY = None
MAX_BACKGROUND_TASKS = 2
_NAVIGATION_BACKGROUND_LANE = "navigation-page-data"
_INTERNAL_BACKGROUND_LANES = {"texture-history", "region-result", _NAVIGATION_BACKGROUND_LANE}


def _release_background_task(thread):
    """Release orphaned workers even if their window was destroyed first."""
    worker = _RUNNING_TASKS.pop(thread, None)
    if worker is not None:
        worker.deleteLater()
        thread.deleteLater()


class BackgroundTaskMixin:
    """Own background task lifecycles without blocking the main window."""

    def _init_background_task_state(self) -> None:
        """Initialize the task registry before the UI is built."""
        self._background_tasks: dict[str, tuple[BackgroundTaskHandle, BackgroundTaskWorker, tuple, Callable, Callable | None]] = {}
        self._background_pending = []
        self._background_preparations = {}
        self._background_committing_lanes = set()
        self._background_revisions = {}
        self._background_key_tasks = {}
        self._background_lanes = {}
        self._background_closed = False
        self._background_progress_callbacks = {}
        self._background_progress_relay = BackgroundTaskProgressRelay(self._handle_background_progress, self)

    def submit_background(
        self, key, fn, on_done, on_error=None, progress=None, *,
        status="Calculating...", cancellable=False, reports_progress=False,
        lane=None, latest=True, prepare=None,
    ) -> int:
        """Submit a GUI-snapshotted callable; workers must own all input data.

        Same-key submissions supersede by default. A named lane with latest=False
        preserves every mutation in FIFO order, including its GUI commit.
        Cancellation-aware callables accept is_cancelled (and report_progress).
        """
        if self._background_closed:
            return -1
        if QThread.currentThread() != self._background_progress_relay.thread():
            raise RuntimeError("Background submissions and snapshots belong to the GUI thread.")
        revision = self._background_revisions.get(key, 0) + 1
        if latest:
            self.cancel_background_key(key)
        self._background_revisions[key] = revision
        task_id = f"key:{key}:{revision}"
        self._background_key_tasks[task_id] = (key, revision, latest)
        self._background_lanes[task_id] = lane
        if prepare is not None:
            def prepare_task():
                nonlocal fn
                fn = prepare()
                return execute
            self._background_preparations[task_id] = prepare_task
        self._background_progress_callbacks[task_id] = progress

        def deliver(callback, value):
            if not self._background_closed and (not latest or self._background_revisions.get(key) == revision):
                callback(value)

        failure = on_error or self._background_error

        def execute(cancelled, report):
            if cancelled():
                raise TaskCancelledError()
            if reports_progress:
                result = fn(cancelled, report)
            else:
                result = fn(cancelled) if cancellable else fn()
            if cancelled():
                raise TaskCancelledError()
            return result

        self._start_background_task(
            task_id, status, execute, lambda value: deliver(on_done, value),
            lambda reason: deliver(failure, reason), cancellable=True,
            reports_progress=True,
        )
        return revision

    def _background_error(self, reason):
        self.status.setText(f"Operation failed: {reason}")

    def cancel_background_key(self, key):
        """Cancel queued and running work for a key without waiting."""
        self._background_revisions[key] = self._background_revisions.get(key, 0) + 1
        for task_id, state in tuple(self._background_key_tasks.items()):
            if state[0] != key:
                continue
            if task_id in self._background_tasks:
                self._background_tasks[task_id][1].request_cancel()
            self._background_pending = [args for args in self._background_pending if args[0] != task_id]
            if task_id not in self._background_tasks:
                self._forget_background_task(task_id)

    def _forget_background_task(self, task_id):
        self._background_key_tasks.pop(task_id, None)
        self._background_lanes.pop(task_id, None)
        self._background_progress_callbacks.pop(task_id, None)
        self._background_preparations.pop(task_id, None)

    def close_background_tasks(self):
        """Reject future delivery and cancel work without blocking Qt shutdown."""
        self._background_closed = True
        self._background_pending.clear()
        self._background_preparations.clear()
        for state in self._background_tasks.values():
            state[1].request_cancel()

    def defer_background_shutdown(self) -> bool:
        """Hide immediately and retry final close after all workers release data."""
        if not self._shutdown_work_pending():
            return False
        if getattr(self, "_background_shutdown_timer", None) is None:
            timer = QTimer(self)
            timer.setInterval(20)

            def retry():
                if not self._shutdown_work_pending():
                    timer.stop()
                    timer.deleteLater()
                    self._background_shutdown_timer = None
                    self.close()

            timer.timeout.connect(retry)
            self._background_shutdown_timer = timer
            timer.start()
        self.hide()
        return True

    def _shutdown_work_pending(self):
        lifecycle = getattr(self, "generation_lifecycle", None)
        thread = getattr(lifecycle, "active_thread", None)
        generation_running = thread is not None and thread.isRunning()
        return bool(_RUNNING_TASKS or generation_running or has_retained_threads()
                    or not settings_writer.is_idle())

    def _drain_background_tasks(self):
        if self._background_closed:
            return
        active_lanes = self._background_committing_lanes | {self._background_lanes.get(key) for key in self._background_tasks}
        for args in tuple(self._background_pending):
            if args not in self._background_pending:
                continue
            if len(self._background_tasks) >= MAX_BACKGROUND_TASKS:
                break
            lane = self._background_lanes.get(args[0])
            if lane is not None and lane in active_lanes:
                continue
            self._background_pending.remove(args)
            self._launch_background_task(*args)
            if args[0] in self._background_tasks:
                active_lanes.add(lane)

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
        if self._background_closed:
            return False
        if task_id in self._background_tasks or any(args[0] == task_id for args in self._background_pending):
            self.status.setText(f"{status} Already running.")
            return False
        self._background_pending.append((task_id, status, task, on_success, on_failure, busy_widgets, cancellable, reports_progress))
        self._drain_background_tasks()
        return True

    def _launch_background_task(
        self, task_id: str, status: str, task: Callable[[], object], on_success: Callable[[object], None],
        on_failure: Callable[[str], None] | None, busy_widgets: tuple, cancellable: bool, reports_progress: bool = False,
    ) -> None:
        """Create and start the worker objects for one registered task."""
        self._set_background_task_widgets(busy_widgets, False)
        show_progress = self._background_lanes.get(task_id) != _NAVIGATION_BACKGROUND_LANE
        if show_progress:
            self.status.setText(status)
            self._show_background_task_progress()
        prepare = self._background_preparations.pop(task_id, None)
        if prepare is not None:
            try:
                task = prepare()
            except Exception as exc:
                (on_failure or self._background_error)(str(exc))
                self._forget_background_task(task_id)
                self._set_background_task_widgets(busy_widgets, True)
                if show_progress:
                    self._hide_background_task_progress()
                return
        worker = BackgroundTaskWorker(task_id, task, cancellable, reports_progress)
        thread = BackgroundTaskHandle(worker)
        _RUNNING_TASKS[thread] = worker

        self._background_tasks[task_id] = (thread, worker, busy_widgets, on_success, on_failure)
        self._connect_background_task(thread, worker)
        global _BACKGROUND_POOL, _COMPLETION_RELAY
        if _BACKGROUND_POOL is None:
            _BACKGROUND_POOL = QThreadPool(QCoreApplication.instance())
            _BACKGROUND_POOL.setMaxThreadCount(MAX_BACKGROUND_TASKS)
            _COMPLETION_RELAY = BackgroundTaskCompletionRelay()
        completion = (WeakMethod(self._finish_background_task), lambda: _release_background_task(thread))
        _BACKGROUND_POOL.start(BackgroundTaskRunnable(thread, _COMPLETION_RELAY, completion))

    def _connect_background_task(self, thread: BackgroundTaskHandle, worker: BackgroundTaskWorker) -> None:
        """Wire a task worker lifecycle without direct UI calls from its thread."""
        worker.progress.connect(self._background_progress_relay.deliver, Qt.ConnectionType.QueuedConnection)

    @Slot(str, str)
    def _handle_background_progress(self: BackgroundTaskHost, task_id: str, message: str) -> None:
        """Display worker progress on the UI thread while its task is active."""
        state = self._background_tasks.get(task_id)
        if not self._background_closed and state is not None and not state[1].is_cancel_requested():
            callback = self._background_progress_callbacks.get(task_id)
            if callback:
                callback(message)
            else:
                self.status.setText(message)

    @Slot()
    def _finish_background_task(self) -> None:
        """Deliver the worker-owned result only after its Qt thread has stopped."""
        task_ids = tuple(
            task_id for task_id, state in self._background_tasks.items() if state[0].isFinished()
        )
        for task_id in task_ids:
            lane = self._background_lanes.get(task_id)
            self._background_committing_lanes.add(lane)
            try:
                self._deliver_finished_background_task(task_id)
            finally:
                self._forget_background_task(task_id)
                self._background_committing_lanes.discard(lane)
        self._drain_background_tasks()

    def _deliver_finished_background_task(self, task_id: str) -> None:
        """Deliver one completed task without relying on Qt sender identity."""
        task_state = self._background_tasks.pop(task_id, None)
        if task_state is None:
            return
        task_thread, worker, busy_widgets, on_success, on_failure = task_state
        outcome = worker.task_outcome()
        self._log_finished_background_task(task_id, outcome)
        _RUNNING_TASKS.pop(task_thread, None)
        worker.deleteLater()
        task_thread.deleteLater()
        if self._background_closed:
            return
        self._set_background_task_widgets(busy_widgets, True)
        if self._background_lanes.get(task_id) != _NAVIGATION_BACKGROUND_LANE:
            self._hide_background_task_progress()
        keyed = self._background_key_tasks.get(task_id)
        if keyed is not None and keyed[2] and self._background_revisions.get(keyed[0]) != keyed[1]:
            return
        if outcome is None:
            self.status.setText("Operation ended without a result.")
            return
        succeeded, result = outcome
        if succeeded:
            try:
                on_success(result)
            except Exception as exc:
                (on_failure or self._background_error)(str(exc))
        elif result is None:
            self.status.setText("Operation stopped.")
        elif on_failure is not None:
            on_failure(str(result))
        else:
            self._background_error(str(result))

    def _log_finished_background_task(self, task_id: str, outcome: object) -> None:
        """Record advanced brick apply result handoff diagnostics only."""
        if task_id == "advanced-brick-apply":
            log_advanced_brick_apply("GUI received completed worker outcome: %s", outcome is not None)

    def cancel_active_background_tasks(self: BackgroundTaskHost) -> bool:
        """Request cancellation of every cooperative background task."""
        pending = any(self._background_lanes.get(args[0]) not in _INTERNAL_BACKGROUND_LANES
                      for args in self._background_pending)
        for key in tuple(self._background_revisions):
            if key not in _INTERNAL_BACKGROUND_LANES:
                self.cancel_background_key(key)
        retained = []
        for args in self._background_pending:
            if self._background_lanes.get(args[0]) in _INTERNAL_BACKGROUND_LANES:
                retained.append(args)
            else:
                self._forget_background_task(args[0])
        self._background_pending = retained
        workers = tuple(state[1] for key, state in self._background_tasks.items()
                        if self._background_lanes.get(key) not in _INTERNAL_BACKGROUND_LANES)
        if not workers and not pending:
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
        remaining = (*self._background_tasks, *(args[0] for args in self._background_pending))
        if (any(self._background_lanes.get(task_id) != _NAVIGATION_BACKGROUND_LANE for task_id in remaining)
                or not hasattr(self, "spinner")):
            return
        self.spinner.setRange(0, 100)
        self.spinner.setValue(0)
        self.spinner.hide()
