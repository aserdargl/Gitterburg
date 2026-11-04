"""Replacing geometry clears undo history before publishing new state."""
from types import SimpleNamespace
from unittest.mock import Mock
from services.result import Result
from PySide6.QtWidgets import QWidget
from ui_components.background_task_mixin import BackgroundTaskMixin
from tests.qt_heartbeat import measure_operation
from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin
from ui_components.main_window_project_restore_mixin import MainWindowProjectRestoreMixin

class HistoryHost(MainWindowGeometryProjectMixin, MainWindowProjectRestoreMixin, BackgroundTaskMixin, QWidget):
    def __init__(self):
        QWidget.__init__(self)
        self._init_background_task_state()
        self.events = []
        self.texture_history = SimpleNamespace(reset=lambda: self.events.append("disk") or Result.ok(None))
        self.texture_operation_tree = SimpleNamespace(reset=lambda: self.events.append("tree"))
        self._update_texture_history_controls = lambda: self.events.append("controls")
        self.status = SimpleNamespace(setText=lambda text: None)

    def reset_probe(self):
        measure_operation(lambda: None, lambda: not self._background_tasks and not self._background_pending)
        self.events.clear()


def test_all_replacement_paths_use_shared_texture_history_reset():
    host = HistoryHost()
    host._clear_texture_preview_cache = Mock()
    host._show_imported_mesh = lambda *args, **kw: host.events.append("import")
    host._bind_imported_texture_selection = Mock()
    host._commit_texture_geometry(SimpleNamespace(mesh=object(), path="new.stl"))
    assert [event for event in host.events if event != "disk"][:2] == ["tree", "controls"]
    assert host.events.index("tree") < host.events.index("import")
    host.reset_probe()
    for name in ("_close_main_render_settings", "_hide_visual_preview", "_update_gradient_button_state", "_clear_render_scene"):
        setattr(host, name, Mock())
    host.plotter = None
    host.preview_hint = SimpleNamespace(show=lambda: host.events.append("cleared"))
    host.current_language = "EN"
    host._clear_current_model_state()
    assert [event for event in host.events if event != "disk"][:2] == ["tree", "controls"]
    assert host.current_mesh is None and host.current_model is None
    assert not host._background_closed
    host.reset_probe()
    host.workspace_objects = SimpleNamespace(restore=lambda _: Result.ok(None))
    host._restore_project_values = lambda *args: host.events.append("restored")
    host.apply_language = Mock()
    assert host.apply_project_state({"version": 5}) == []
    assert [event for event in host.events if event != "disk"][:3] == ["tree", "controls", "restored"]
    host.reset_probe()
