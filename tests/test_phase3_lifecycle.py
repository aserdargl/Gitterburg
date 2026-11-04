"""Close-during-work must retain workers and reject deferred GUI commits."""
from time import sleep
from unittest.mock import Mock

from PySide6.QtCore import QThread, QTimer

from services.generation_lifecycle import GenerationLifecycle
from tests.qt_heartbeat import measure_operation
from tests.test_generation_lifecycle import make_request
from tests.test_keyed_background_tasks import TaskHost
from ui_components.gui_slices import GuiSlices
from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin


def test_close_during_generation_keeps_event_loop_running(qt_application):
    class Host(MainWindowGeometryProjectMixin, TaskHost):
        pass

    class Thread(QThread):
        def run(self):
            sleep(.3)

    host = Host()
    host._close_main_render_settings = Mock()
    host._save_left_panel_state = Mock()
    host.stop_active_operations = Mock()
    host.generation_lifecycle = GenerationLifecycle()
    thread, worker = Thread(), Mock()
    host.generation_lifecycle.start(make_request(1), thread, worker)
    previous = qt_application.quitOnLastWindowClosed()
    qt_application.setQuitOnLastWindowClosed(False)

    def start():
        host.show()
        thread.start()
        host.close()
        assert not host.isVisible()
        assert thread.isRunning()

    try:
        maximum, p95 = measure_operation(start, lambda: not thread.isRunning()
                                         and host._background_shutdown_timer is None)
        assert maximum < 100
        worker.cancel.assert_called_once()
        print(f"close during generation: max={maximum:.1f}, p95={p95:.1f} ms")
    finally:
        qt_application.setQuitOnLastWindowClosed(previous)
        thread.deleteLater()
        host.deleteLater()


def test_close_cancels_incremental_widget_commits(qt_application):
    host = TaskHost()
    completed, slices = [], []

    def steps():
        for index in range(30):
            sleep(.01)
            slices.append(index)
            yield

    def start():
        GuiSlices(host, steps(), completed.append, completed.append)
        QTimer.singleShot(40, host.close)

    maximum, p95 = measure_operation(start, lambda: host._background_closed and not host._gui_slice_tasks)
    assert maximum < 100
    assert completed == []
    assert len(slices) < 30
    print(f"close during GUI slices: max={maximum:.1f}, p95={p95:.1f} ms")
