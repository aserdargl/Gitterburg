"""Structural host coverage and unchanged duplicate-task status behavior."""

import ast
import inspect
from unittest.mock import Mock

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QLabel

from main_ui import GitterburgApp
from ui_components.background_task_host import BackgroundTaskHost
from ui_components.background_task_mixin import BackgroundTaskMixin


def test_real_app_mro_provides_background_task_host_state():
    """Inspect real providers without constructing the VTK main window."""
    providers = {}
    for cls in GitterburgApp.__mro__:
        if cls.__module__.startswith(('ui_components.', 'main_ui')):
            for node in ast.walk(ast.parse(inspect.getsource(cls))):
                if (isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store)
                        and isinstance(node.value, ast.Name) and node.value.id == 'self'):
                    providers.setdefault(node.attr, cls)
    expected = {
        'status': 'ui_components.main_window_layout',
        'spinner': 'ui_components.main_window_layout',
        'generation_lifecycle': 'main_ui',
        '_background_tasks': 'ui_components.background_task_mixin',
        '_background_progress_relay': 'ui_components.background_task_mixin',
    }
    assert set(BackgroundTaskHost.__annotations__) == set(expected)
    for member, module in expected.items():
        assert providers[member].__module__ == module
    # Every external self access, including literal reflection, must be covered.
    tree = ast.parse(inspect.getsource(BackgroundTaskMixin))
    accesses = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
                and isinstance(n.value, ast.Name) and n.value.id == 'self'}
    accesses.update(n.args[1].value for n in ast.walk(tree)
                    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                    and n.func.id in {'getattr', 'hasattr'}
                    and isinstance(n.args[0], ast.Name) and n.args[0].id == 'self'
                    and isinstance(n.args[1], ast.Constant))
    methods = {n.name for n in tree.body[0].body if isinstance(n, ast.FunctionDef)}
    internal = {"_background_shutdown_timer", "_background_committing_lanes", "_background_preparations", "_background_pending", "_background_revisions", "_background_key_tasks",
                "_background_lanes", "_background_closed", "_background_progress_callbacks"}
    qt_window_methods = {"hide", "close"}
    assert accesses - methods == set(expected) | internal | qt_window_methods


def test_duplicate_task_preserves_registry_and_sets_existing_status(qt_application):
    """A duplicate must not launch work or change progress/worker ownership."""
    class Host(BackgroundTaskMixin, QObject):
        def __init__(self):
            super().__init__()
            self.status = QLabel()
            self._init_background_task_state()

    host = Host()
    state = (Mock(), Mock(), (), Mock(), None)
    host._background_tasks['export'] = state
    host._launch_background_task = Mock()
    host._show_background_task_progress = Mock()
    busy_widget = Mock()
    task, on_success = Mock(), Mock()
    try:
        assert not host._start_background_task(
            'export', 'Exporting', task, on_success, busy_widgets=(busy_widget,)
        )
        assert host.status.text() == 'Exporting Already running.'
        assert host._background_tasks == {'export': state}
        assert host._background_progress_relay.parent() is host
        host._launch_background_task.assert_not_called()
        host._show_background_task_progress.assert_not_called()
        busy_widget.setEnabled.assert_not_called()
        task.assert_not_called()
        on_success.assert_not_called()
    finally:
        host.status.deleteLater()
        host.deleteLater()
        qt_application.processEvents()
