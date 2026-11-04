"""Regression coverage for the shared non-blocking task worker."""

from services.background_task_worker import BackgroundTaskWorker
from services.task_cancellation import TaskCancelledError




def test_progress_task_receives_cancellation_and_emits_progress() -> None:
    """STEP progress and Stop must share the existing task lifecycle."""
    messages = []
    def task(check, report):
        report("joining")
        return check()

    worker = BackgroundTaskWorker("step", task, cancellable=True, reports_progress=True)
    worker.progress.connect(lambda task_id, message: messages.append((task_id, message)))
    worker.request_cancel()
    worker.run()
    assert messages == [("step", "joining")]
    assert worker.task_outcome() == (True, True)


def test_worker_returns_task_result_through_finished_signal() -> None:
    """Successful export work must return without touching a UI callback."""
    results = []
    worker = BackgroundTaskWorker("mesh-export", lambda: "output.stl")
    worker.finished.connect(lambda task_id, output: results.append((task_id, output)))

    worker.run()

    assert results == [("mesh-export", "output.stl")]


def test_worker_returns_task_error_through_failed_signal() -> None:
    """Export errors must be delivered to the UI after worker cleanup."""
    failures = []
    worker = BackgroundTaskWorker("solid-export", lambda: (_ for _ in ()).throw(ValueError("disk full")))
    worker.failed.connect(lambda task_id, reason: failures.append((task_id, reason)))

    worker.run()

    assert failures == [("solid-export", "disk full")]


def test_worker_returns_cancellation_without_an_error() -> None:
    """A cooperative stop must not be reported as a failed task."""
    cancellations = []
    worker = BackgroundTaskWorker("brick-bake", lambda _check: (_ for _ in ()).throw(TaskCancelledError()), cancellable=True)
    worker.cancelled.connect(cancellations.append)

    worker.run()

    assert cancellations == ["brick-bake"]


def test_background_task_delivery_reads_worker_outcome_after_thread_finish() -> None:
    from types import SimpleNamespace
    from unittest.mock import Mock
    from ui_components.background_task_mixin import BackgroundTaskMixin

    delivered = []
    worker = BackgroundTaskWorker("export", lambda: "mesh.stl")
    thread = Mock()
    thread.isFinished.return_value = False
    host = SimpleNamespace(_background_tasks={"export": (thread, worker, (), delivered.append, None)})
    host._background_closed = False
    host._background_committing_lanes = set()
    host._forget_background_task = Mock()
    host._background_key_tasks = {}
    host._background_revisions = {}
    host._background_lanes = {}
    host._background_progress_callbacks = {}
    host._drain_background_tasks = Mock()
    host._deliver_finished_background_task = lambda key: BackgroundTaskMixin._deliver_finished_background_task(host, key)
    host._log_finished_background_task = Mock()
    host._set_background_task_widgets = Mock()
    host._hide_background_task_progress = Mock()
    worker.run()
    BackgroundTaskMixin._finish_background_task(host)
    assert delivered == [], "UI must wait for the thread to stop even when the outcome exists"
    thread.isFinished.return_value = True
    BackgroundTaskMixin._finish_background_task(host)
    BackgroundTaskMixin._finish_background_task(host)
    assert delivered == ["mesh.stl"]
    assert host._background_tasks == {}
    thread.deleteLater.assert_called_once_with()


def test_real_thread_finish_delivers_the_worker_outcome(qt_application) -> None:
    """Exercise the actual Qt connection from thread completion to UI delivery."""
    from time import monotonic
    from PySide6.QtCore import QObject
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QLabel
    from ui_components.background_task_mixin import BackgroundTaskMixin

    class Host(BackgroundTaskMixin, QObject):
        def __init__(self):
            super().__init__()
            self.status = QLabel()
            self._init_background_task_state()

    host = Host()
    delivered = []
    host._start_background_task("export", "Working", lambda: "mesh.stl", delivered.append)
    thread = host._background_tasks["export"][0]
    deadline = monotonic() + 2.0
    try:
        while not delivered and monotonic() < deadline:
            QTest.qWait(10)
        assert delivered == ["mesh.stl"], "A stopped Qt worker must deliver its stored result to the UI"
        assert host._background_tasks == {}
    finally:
        # Keep a failed assertion from leaving a live QThread during teardown.
        if host._background_tasks:
            thread.quit()
            assert thread.wait(2000), "Background test worker failed to stop"
        host.deleteLater()
        qt_application.processEvents()
