"""Shared offscreen hosts with explicit Qt lifetime management."""

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QTimer
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

from test_bottom_workbench_layout import window as _workbench_window

_ACTIVE_HOSTS = set()


@pytest.fixture(scope="module", name="window")
def behavior_window(tmp_path_factory):
    """Reuse the isolated real application, disabling only native rendering."""
    previous = set(QApplication.topLevelWidgets())
    generator = _workbench_window.__wrapped__(tmp_path_factory)
    instance = next(generator)
    _ACTIVE_HOSTS.add(instance)
    try:
        yield instance
    finally:
        for name in ("hybrid_opacity_filter", "region_opacity_filter"):
            event_filter = getattr(instance, name, None)
            if event_filter is not None and isValid(event_filter):
                QApplication.instance().removeEventFilter(event_filter)
                if event_filter.parent() is None:
                    event_filter.deleteLater()
        for timer in instance.findChildren(QTimer):
            timer.stop()
        _ACTIVE_HOSTS.discard(instance)
        generator.close()
        _dispose_widgets(previous)


@pytest.fixture
def clean_widgets(qt_application):
    """Own standalone test widgets; module hosts own their complete lifetime."""
    previous = set(QApplication.topLevelWidgets())
    yield
    if not _ACTIVE_HOSTS:
        _dispose_widgets(previous)


def _dispose_widgets(previous):
    for widget in set(QApplication.topLevelWidgets()) - previous:
        if not isValid(widget):
            continue
        for timer in widget.findChildren(QTimer):
            timer.stop()
        widget.close()
        widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()


def containing_layout(layout, widget):
    """Find a control's row through nested layouts and intermediate widgets."""
    if layout is None:
        return None
    if layout.indexOf(widget) >= 0:
        return layout
    for index in range(layout.count()):
        item = layout.itemAt(index)
        child = item.layout()
        if child is None and item.widget() is not None:
            child = item.widget().layout()
        found = containing_layout(child, widget)
        if found is not None:
            return found
    return None


def select_mode(window, family, mode):
    """Navigate only when necessary; preserve the real lazy page construction."""
    if window.current_main_tab != family:
        window.switch_main_tab(family)
    if window.current_mode != mode:
        window.switch_sub_tab(mode)
