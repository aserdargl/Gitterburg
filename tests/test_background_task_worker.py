"""Regression coverage for the shared non-blocking task worker."""

from services.background_task_worker import BackgroundTaskWorker
from services.task_cancellation import TaskCancelledError
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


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
    """UI delivery must wait for the stopped worker without queued signal races."""
    source = (ROOT / "ui_components" / "background_task_mixin.py").read_text(encoding="utf-8")

    worker = (ROOT / "services" / "background_task_worker.py").read_text(encoding="utf-8")
    assert "thread.finished.connect(self._finish_background_task)" in source
    assert "outcome = worker.task_outcome()" in source
    assert "self._outcome = (True, result)" in worker
