"""Drain and reset process-global Qt scheduling state between tests."""
import gc
from time import monotonic

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import isValid


def drain_qt_runtime(timeout_seconds=10):
    """Finish real work and queued GUI commits; fail rather than discard leaks."""
    from services import render_scheduler
    from services.qt_thread_retention import has_retained_threads
    from services.serial_settings_writer import settings_writer
    from ui_components import background_task_mixin as background

    deadline = monotonic() + timeout_seconds
    while True:
        QApplication.processEvents()
        pool = background._BACKGROUND_POOL
        active = pool is not None and pool.activeThreadCount() != 0
        slices = any(getattr(widget, "_gui_slice_tasks", ()) for widget in QApplication.topLevelWidgets())
        pending = (active or background._RUNNING_TASKS or render_scheduler._pending
                   or has_retained_threads() or slices or not settings_writer.is_idle())
        if not pending:
            break
        assert monotonic() < deadline, (
            f"Unfinished Qt work: pool={active}, tasks={len(background._RUNNING_TASKS)}, "
            f"renders={len(render_scheduler._pending)}, retained={has_retained_threads()}, "
            f"slices={slices}, settings={not settings_writer.is_idle()}"
        )
        QTest.qWait(5)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()


def settle_qt_setup():
    """Finish fixture construction and collect its cycles before timing work."""
    drain_qt_runtime()
    gc.collect()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QTest.qWait(150)


def reset_qt_runtime():
    """Release idle pool threads, relays and completed settings diagnostics."""
    from services.serial_settings_writer import settings_writer
    from ui_components.gui_slices import GuiSlices
    from services import render_scheduler
    from ui_components import background_task_mixin as background

    drain_qt_runtime()
    assert not render_scheduler._pending
    assert not background._RUNNING_TASKS
    if background._BACKGROUND_POOL is not None:
        assert background._BACKGROUND_POOL.waitForDone(0)
        background._BACKGROUND_POOL.deleteLater()
        background._BACKGROUND_POOL = None
    if background._COMPLETION_RELAY is not None:
        background._COMPLETION_RELAY.deleteLater()
        background._COMPLETION_RELAY = None
    settings_writer.errors.clear()
    GuiSlices.step_observer = None
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    # Release Python signal/closure cycles left by destroyed Qt trees here,
    # rather than collecting another test's wrappers inside a later Qt slot.
    gc.collect()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _registered_widgets(roots):
    """Include unparented persistence controls owned by longer-lived hosts."""
    from types import FunctionType, MethodType, ModuleType

    pending, visited, widgets = list(roots), set(), set()
    while pending:
        value = pending.pop()
        if id(value) in visited:
            continue
        visited.add(id(value))
        if isinstance(value, (FunctionType, MethodType, ModuleType, type)):
            continue
        if isinstance(value, dict):
            pending.extend(value.values())
        elif isinstance(value, (tuple, list, set)):
            pending.extend(value)
        else:
            if isinstance(value, QWidget):
                widgets.add(value)
            try:
                pending.extend(vars(value).values())
            except TypeError:
                pass
    return widgets


@pytest.fixture(autouse=True)
def qt_runtime_isolation(qt_application):
    """Every test starts and ends with an idle, independent scheduler runtime."""
    from source_behavior_fixtures import _owned_by_active_host

    reset_qt_runtime()
    previous = set(QApplication.topLevelWidgets())
    quit_on_close = qt_application.quitOnLastWindowClosed()
    yield
    drain_qt_runtime()
    registered = _registered_widgets(previous)
    for widget in set(QApplication.topLevelWidgets()) - previous:
        if widget in registered:
            continue
        if not isValid(widget):
            continue
        ancestor = widget.parent()
        while ancestor is not None and ancestor not in previous:
            ancestor = ancestor.parent()
        if ancestor in previous or _owned_by_active_host(widget):
            continue
        for timer in widget.findChildren(QTimer):
            timer.stop()
        # Partial behavior hosts do not own the application's close services.
        widget.hide()
        widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    reset_qt_runtime()
    qt_application.setQuitOnLastWindowClosed(quit_on_close)
