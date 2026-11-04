"""Keyed scheduling, lifetime, affinity and responsiveness regressions."""
from time import sleep
from threading import Lock, Event

from PySide6.QtCore import QThread, QTimer
from PySide6.QtWidgets import QLabel, QWidget

from tests.qt_heartbeat import measure_operation
from ui_components.background_task_mixin import BackgroundTaskMixin


class TaskHost(BackgroundTaskMixin, QWidget):
    def __init__(self):
        super().__init__()
        self.status = QLabel(self)
        self._init_background_task_state()

    def closeEvent(self, event):
        self.close_background_tasks()
        super().closeEvent(event)


def test_heartbeat_detects_blocking():
    done = []
    maximum, _ = measure_operation(lambda: (sleep(.3), done.append(True)), lambda: bool(done))
    assert maximum >= 250


def test_worker_responsive_and_gui_commit(qt_application):
    host = TaskHost()
    done = []

    def work():
        assert QThread.currentThread() != qt_application.thread()
        sleep(.3)
        return 42

    def commit(value):
        assert QThread.currentThread() == qt_application.thread()
        done.append(value)

    maximum, p95 = measure_operation(lambda: host.submit_background("work", work, commit), lambda: bool(done))
    assert maximum < 100
    assert p95 < 100
    assert done == [42]
    print(f"worker heartbeat max={maximum:.1f} p95={p95:.1f} ms")


def test_latest_wins_and_cooperative_cancel():
    host = TaskHost()
    done, cancelled = [], []
    started = Event()

    def old(is_cancelled):
        started.set()
        while not is_cancelled():
            sleep(.005)
        cancelled.append(True)
        return "old"

    def start():
        host.submit_background("same", old, done.append, cancellable=True)
        def submit_new():
            if started.is_set():
                host.submit_background("same", lambda: "new", done.append)
            else:
                QTimer.singleShot(5, submit_new)
        QTimer.singleShot(5, submit_new)

    measure_operation(start, lambda: bool(done) and not host._background_tasks)
    assert done == ["new"]
    assert cancelled


def test_close_drops_results_and_errors():
    host = TaskHost()
    delivered = []

    def start():
        host.submit_background("closing", lambda: (sleep(.3), 1), delivered.append, delivered.append)
        host.close()

    measure_operation(start, lambda: not host._background_tasks)
    assert delivered == []


def test_errors_delivered_on_gui(qt_application):
    host = TaskHost()
    errors = []

    def fail():
        raise ValueError("expected")

    def failed(reason):
        assert QThread.currentThread() == qt_application.thread()
        errors.append(reason)

    measure_operation(lambda: host.submit_background("error", fail, errors.append, failed), lambda: bool(errors))
    assert errors == ["expected"]
    measure_operation(lambda: host.submit_background("error", fail, errors.append), lambda: "expected" in host.status.text())


def test_bounded_concurrency_and_fifo_lane():
    host = TaskHost()
    lock = Lock()
    active, peak = 0, 0
    committed = []

    def work(index):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        sleep(.03)
        with lock:
            active -= 1
        return index

    def start():
        for index in range(6):
            host.submit_background("history", lambda index=index: work(index), committed.append, lane="history", latest=False)
        for index in range(6, 10):
            host.submit_background(str(index), lambda index=index: work(index), committed.append)

    measure_operation(start, lambda: len(committed) == 10)
    assert peak <= 2
    assert [i for i in committed if i < 6] == list(range(6))


def test_destroyed_window_drops_delivery_and_releases_worker(qt_application):
    from ui_components.background_task_mixin import _RUNNING_THREADS
    import shiboken6
    host = TaskHost()
    delivered = []
    started = Event()

    def work():
        started.set()
        sleep(.1)
        return 42

    def start():
        host.submit_background("destroy", work, delivered.append)
        shiboken6.delete(host)

    measure_operation(start, lambda: started.is_set() and not _RUNNING_THREADS)
    assert delivered == []


def test_cancel_invalidates_completed_result_and_queued_metadata():
    host = TaskHost()
    delivered = []

    def start():
        for index in range(2):
            host.submit_background(str(index), lambda: sleep(.03), lambda _: None)
        host.submit_background("queued", lambda: 1, delivered.append)
        host.cancel_background_key("queued")
        assert not any(state[0] == "queued" for state in host._background_key_tasks.values())

    measure_operation(start, lambda: not host._background_tasks)
    assert delivered == []


def test_commit_failure_and_snapshot_failure_are_reported():
    host = TaskHost()
    errors = []

    def fail(*args):
        raise ValueError("expected")

    measure_operation(lambda: host.submit_background("commit", lambda: 1, fail, errors.append), lambda: bool(errors))
    assert errors == ["expected"]
    errors.clear()
    host.submit_background("snapshot", lambda: 1, fail, errors.append, prepare=fail)
    assert errors == ["expected"]
    assert not host._background_tasks and not host._background_key_tasks
