"""Retain cancelled Qt workers until their threads finish naturally."""
_running = {}


def retain_thread(thread, worker):
    """Keep both wrappers alive after a dialog drops its active handles."""
    _running[thread] = worker
    thread.finished.connect(lambda: _running.pop(thread, None))


def has_retained_threads():
    """Report threads whose asynchronous teardown is still pending."""
    return bool(_running)
