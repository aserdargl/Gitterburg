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
    _dispose_widgets(previous)



def _owned_by_active_host(widget):
    ancestor = widget
    while ancestor is not None and isValid(ancestor):
        if ancestor in _ACTIVE_HOSTS:
            return True
        ancestor = ancestor.parent()
    return any(value is widget for host in _ACTIVE_HOSTS for value in vars(host).values())


def _dispose_widgets(previous):
    for widget in set(QApplication.topLevelWidgets()) - previous:
        if not isValid(widget):
            continue
        if _owned_by_active_host(widget):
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


@pytest.fixture
def texture_page_factory(qt_application):
    """Build real Texture pages with explicit recordable UI dependencies only."""
    from types import MethodType
    from unittest.mock import Mock
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from ui_components.main_window_form_mixin import MainWindowFormMixin
    from ui_components.mode_pages import ModePageBuilder

    previous = set(QApplication.topLevelWidgets())

    def build(mode="Texture Studio", callbacks=None):
        owner = QWidget()
        owner.inputs, owner.input_meta, owner.page_meta = {}, {}, {}
        owner.current_language = "EN"
        owner.current_main_tab = "texture"
        owner.current_mode = mode
        owner.mode_titles = {}
        for name in (
            "_clear_brick_pattern_preview", "_restore_texture_preview_mesh", "_update_texture_history_controls",
            "apply_selected_surface_remesh", "apply_subdivision", "choose_advanced_brick_color",
            "clear_faces", "delete_texture_operation_nodes",
            "edit_applied_advanced_brick_pattern", "edit_texture_operation_node", "import_texture_stl",
            "load_image_file", "on_brush_radius_changed", "on_surface_angle_changed",
            "preview_texture_operation", "redo_texture_geometry", "rotate_advanced_brick_angle_quarter_turn",
            "save_current_surface_mesh", "schedule_texture_preview", "set_advanced_brick_angle",
            "set_selection_mode", "set_texture_live_preview_enabled", "undo_texture_geometry",
            "undo_texture_operation_node",
        ):
            setattr(owner, name, Mock())
        for name, callback in (callbacks or {}).items():
            setattr(owner, name, callback)
        for name in ("_datenburg_form_stylesheet", "_global_dropdown_style", "_global_line_edit_style"):
            setattr(owner, name, MethodType(getattr(MainWindowFormMixin, name), owner))
        owner.page_builder = ModePageBuilder(owner)
        page = owner.page_builder.create_mode_page(mode)
        QVBoxLayout(owner).addWidget(page)
        return owner, page

    try:
        yield build
    finally:
        _dispose_widgets(previous)
