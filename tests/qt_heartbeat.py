"""Reusable Qt heartbeat including submission and GUI completion latency."""
from time import perf_counter

from PySide6.QtCore import QEventLoop, QTimer


def measure_operation(start, finished, timeout_ms=5000):
    """Return max/p95 heartbeat intervals in milliseconds for an operation."""
    loop = QEventLoop()
    samples = []
    previous = perf_counter()
    timed_out = False

    def tick():
        nonlocal previous
        now = perf_counter()
        samples.append((now - previous) * 1000)
        previous = now
        if finished():
            loop.quit()

    def timeout():
        nonlocal timed_out
        timed_out = True
        loop.quit()

    timer = QTimer()
    timer.setInterval(5)
    timer.timeout.connect(tick)
    deadline = QTimer()
    deadline.setSingleShot(True)
    deadline.timeout.connect(timeout)
    timer.start()
    deadline.start(timeout_ms)
    QTimer.singleShot(0, start)
    loop.exec()
    timer.stop()
    deadline.stop()
    assert not timed_out, "Background operation timed out"
    ordered = sorted(samples)
    return max(samples), ordered[min(len(ordered) - 1, int(len(ordered) * .95))]
