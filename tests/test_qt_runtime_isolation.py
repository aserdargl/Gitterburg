"""Fixture-level regression for real queued work and process-global cleanup."""
from time import sleep
from unittest.mock import Mock

import pytest

from tests.qt_runtime_isolation import reset_qt_runtime
from tests.test_keyed_background_tasks import TaskHost


def test_runtime_reset_delivers_work_before_releasing_pool(qt_application):
    from services import render_scheduler
    from ui_components import background_task_mixin as background

    from ui_components.gui_slices import GuiSlices

    host = TaskHost()
    delivered = []
    window = Mock()
    host.submit_background("fixture-drain", lambda: (sleep(.03), 42)[1], delivered.append)
    render_scheduler.request_render(window)
    sliced = []

    def steps():
        sliced.append(1)
        yield
        sliced.append(2)

    GuiSlices(host, steps(), lambda _: sliced.append(3), lambda error: pytest.fail(str(error)))
    reset_qt_runtime()
    assert delivered == [42]
    assert sliced == [1, 2, 3]
    assert not host._gui_slice_tasks
    window.Render.assert_called_once_with()
    assert not background._RUNNING_TASKS
    assert not render_scheduler._pending
    assert background._BACKGROUND_POOL is None
    assert background._COMPLETION_RELAY is None
    host.close()
    host.deleteLater()
