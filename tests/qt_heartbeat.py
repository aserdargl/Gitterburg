"""Reusable Qt heartbeat including submission and GUI completion latency."""
from time import perf_counter

from PyQt6.QtCore import QEventLoop, QObject, QTimer, pyqtSlot as Slot


class HeartbeatProbe(QObject):
    """Use real QObject slots so timer callbacks cannot outlive their receiver."""

    def __init__(self, start, finished, timeout_ms, start_delay_ms):
        super().__init__()
        self.operation = start
        self.finished = finished
        self.samples = []
        self.previous = perf_counter()
        self.started = False
        self.error = None
        self.timed_out = False
        self.loop = QEventLoop(self)
        self.heartbeat = QTimer(self)
        self.heartbeat.setInterval(5)
        self.heartbeat.timeout.connect(self.tick)
        self.deadline = QTimer(self)
        self.deadline.setSingleShot(True)
        self.deadline.timeout.connect(self.timeout)
        self.submission = QTimer(self)
        self.submission.setSingleShot(True)
        self.submission.timeout.connect(self.begin)
        self.heartbeat.start()
        self.deadline.start(timeout_ms)
        self.submission.start(start_delay_ms)

    @Slot()
    def begin(self):
        try:
            self.operation()
        except Exception as exc:
            self.error = exc
            self.loop.quit()
        finally:
            self.started = True

    @Slot()
    def tick(self):
        now = perf_counter()
        self.samples.append((now - self.previous) * 1000)
        self.previous = now
        if self.started and self.finished():
            self.loop.quit()

    @Slot()
    def timeout(self):
        self.timed_out = True
        self.loop.quit()


def measure_operation(start, finished, timeout_ms=5000, *, start_delay_ms=0):
    """Return max/p95 heartbeat intervals in milliseconds for an operation."""
    probe = HeartbeatProbe(start, finished, timeout_ms, start_delay_ms)
    probe.loop.exec()
    for timer in (probe.heartbeat, probe.deadline, probe.submission):
        timer.stop()
    try:
        if probe.error is not None:
            raise probe.error
        assert not probe.timed_out, "Background operation timed out"
        ordered = sorted(probe.samples)
        return max(ordered), ordered[min(len(ordered) - 1, int(len(ordered) * .95))]
    finally:
        probe.operation = None
        probe.finished = None
        probe.deleteLater()
