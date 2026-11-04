"""Cancellation ownership and clear ordering through real mixin entry points."""
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QWidget
from source_behavior_fixtures import clean_widgets as clean_widgets
from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin
from ui_components.main_window_mode_state_mixin import MainWindowModeStateMixin
from ui_components.region_studio_contacts_mixin import RegionStudioContactsMixin

@pytest.mark.usefixtures("clean_widgets")
def test_clear_and_close_use_shared_stop_path():
    class Host(MainWindowGeometryProjectMixin, QWidget):
        pass
    host = Host()
    calls = []
    host.stop_active_operations = lambda: calls.append("stop") or True
    host._clear_current_model_state = lambda: calls.append("clear")
    host.close_background_tasks = Mock()
    host.defer_background_shutdown = Mock(return_value=False)
    host._close_main_render_settings = Mock()
    host._save_left_panel_state = Mock()
    host.generation_lifecycle = SimpleNamespace(stop_thread_for_shutdown=Mock())
    host.clear_current_model()
    assert calls == ["stop", "clear"]
    host.closeEvent(QCloseEvent())
    assert calls == ["stop", "clear", "stop"]
    host.generation_lifecycle.stop_thread_for_shutdown.assert_called_once()
    # Teardown may call closeEvent again; it still owns no real workers.

@pytest.mark.parametrize("stopped", [False, True])
def test_shared_stop_cancels_every_owner(stopped):
    host = MainWindowGeometryProjectMixin()
    host.topology_workspace = SimpleNamespace(cancel=Mock())
    host.cancel_active_generation = Mock(return_value=stopped)
    host.cancel_active_background_tasks = Mock(return_value=False)
    host.page_builder = SimpleNamespace(cancel_region_generation=Mock(return_value=False))
    assert host.stop_active_operations() is stopped
    for callback in (host.topology_workspace.cancel, host.cancel_active_generation,
                     host.cancel_active_background_tasks, host.page_builder.cancel_region_generation):
        callback.assert_called_once_with()

def test_fdm_stop_does_not_bypass_shared_stop_path():
    host = SimpleNamespace(stop_active_operations=Mock(), cancel_active_generation=Mock(), status=Mock())
    MainWindowModeStateMixin.stop_fdm_printing_operation(host)
    host.stop_active_operations.assert_called_once_with()
    host.cancel_active_generation.assert_not_called()
    host.status.setText.assert_called_once_with("FDM operation stopped.")

def test_region_clear_stops_work_before_clearing():
    calls = []
    app = SimpleNamespace(cancel_background_key=Mock(), stop_active_operations=lambda: calls.append("stop"), current_mode="Region Studio",
                          region_live_preview_scheduler=SimpleNamespace(cancel_all=lambda: calls.append("cancel")),
                          _clear_current_model_state=lambda: calls.append("clear"), region_studio_status=Mock(), status=Mock())
    host = SimpleNamespace(app=app, _region_studio_refresh_table=lambda: calls.append("table"), _region_contacts_refresh=Mock())
    RegionStudioContactsMixin._region_studio_clear(host)
    assert calls == ["stop", "cancel", "table", "clear"]
    assert app.region_studio_project.regions == []
