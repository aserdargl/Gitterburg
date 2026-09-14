"""Check actual Qt thread delivery in an isolated event loop."""

import subprocess
import sys


PROGRESS_THREAD_PROBE = """
from PySide6.QtCore import QCoreApplication, QObject, QThread, Qt, QTimer
from services.background_task_worker import BackgroundTaskWorker
from ui_components.background_task_progress_relay import BackgroundTaskProgressRelay

app = QCoreApplication([])
parent = QObject()
deliveries = []
callback = lambda task, message: deliveries.append(QThread.currentThread() == app.thread())
relay = BackgroundTaskProgressRelay(callback, parent)
thread = QThread()
task = lambda check, progress: progress('joining')
worker = BackgroundTaskWorker('step', task, True, True)
worker.moveToThread(thread)
thread.started.connect(worker.run)
worker.progress.connect(relay.deliver, Qt.ConnectionType.QueuedConnection)
worker.finished.connect(thread.quit)
thread.finished.connect(app.quit)
QTimer.singleShot(5000, app.quit)
thread.start()
app.exec()
thread.quit()
assert thread.wait(1000)
assert deliveries == [True], deliveries
"""


def test_progress_is_delivered_on_the_main_thread():
    """Progress must never update a widget from the exporting QThread."""
    result = subprocess.run([sys.executable, "-c", PROGRESS_THREAD_PROBE], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr

