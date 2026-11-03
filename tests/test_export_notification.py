from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QWidget, QPushButton

from source_behavior_fixtures import clean_widgets  # noqa: F401
from ui_components import export_notification as notification
from ui_components.main_window_geometry_project_mixin import (
    MainWindowGeometryProjectMixin,
)
from ui_components.region_studio_visual_sync_mixin import RegionStudioVisualSyncMixin

pytestmark = pytest.mark.usefixtures("clean_widgets")


def test_export_notification_has_required_actions_and_timeout(monkeypatch, tmp_path):
    scheduled = []
    monkeypatch.setattr(
        notification,
        "QTimer",
        SimpleNamespace(
            singleShot=lambda delay, callback: scheduled.append((delay, callback))
        ),
    )
    opened = []
    monkeypatch.setattr(
        notification.QDesktopServices,
        "openUrl",
        lambda url: opened.append(url.toLocalFile()),
    )
    parent = QWidget()
    path = tmp_path / "part.stl"
    box = notification.ExportNotification(parent, path)
    assert scheduled[0][0] == 3000
    buttons = {button.text(): button for button in box.findChildren(QPushButton)}
    assert set(buttons) == {"Open Folder", "Open File"}
    for label, expected in [("Open Folder", path.parent), ("Open File", path)]:
        box.show()
        buttons[label].click()
        assert Path(opened[-1]) == expected
        assert box.isHidden()
    box.show()
    scheduled[0][1]()
    assert box.isHidden()


def test_main_stl_export_shows_export_notification(monkeypatch):
    from ui_components import main_window_geometry_project_mixin as module

    host = MainWindowGeometryProjectMixin()
    host._current_export_sources = Mock(return_value=(object(), object()))
    host._start_background_task = Mock()
    host.status = Mock()
    host.tr = lambda key: "Saved {path}"
    notify = Mock()
    monkeypatch.setattr(module, "show_export_notification", notify)
    host._start_surface_mesh_export("part.stl", "stl")
    task = host._start_background_task.call_args.args
    assert task[0] == "surface-mesh-export"
    notify.assert_not_called()
    task[3](["part.stl"])
    notify.assert_called_once_with(host, "part.stl")
    host.status.setText.assert_called_once_with("Saved part.stl")


def test_region_studio_export_uses_shared_notification_path():
    host = RegionStudioVisualSyncMixin()
    host.app = SimpleNamespace(
        region_studio_project=SimpleNamespace(regions=[]),
        status=Mock(),
        _show_export_notification=Mock(),
        _start_background_task=Mock(),
    )
    host._start_region_studio_mesh_export("region.stl", "stl")
    task = host.app._start_background_task.call_args.args
    assert task[0] == "region-studio-mesh-export"
    host.app._show_export_notification.assert_not_called()
    task[3](Path("region.stl"))
    host.app._show_export_notification.assert_called_once_with("region.stl")
