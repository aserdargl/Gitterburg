"""Preparation errors must never leave a running-stage message on the main UI."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from services.result import Result
from services.topology_models import TOPOLOGY_MODE
from ui_components.topology_workspace import TopologyWorkspace


@pytest.mark.parametrize("message,format_text", [
    ("The retained volume conflicts with protected regions.", "Failed"),
    ("Topology operation cancelled.", "Cancelled"),
])
def test_failure_replaces_preparing_message_and_reveals_error(monkeypatch, message, format_text):
    page = SimpleNamespace(status=Mock(), result_label=Mock(), progress=Mock(), scroll=Mock())
    window = SimpleNamespace(current_mode=TOPOLOGY_MODE, status=Mock())
    owner = SimpleNamespace(page=page, app=window, output=object())
    monkeypatch.setattr("ui_components.topology_workspace.QTimer.singleShot", lambda _delay, callback: callback())
    TopologyWorkspace._optimization_completed(owner, Result.fail(message))
    assert owner.output is None
    window.status.setText.assert_called_once_with(message)
    page.status.setText.assert_called_once_with(message)
    page.progress.setFormat.assert_called_once_with(format_text)
    page.scroll.ensureWidgetVisible.assert_called_once_with(page.status)


def test_background_failure_does_not_replace_another_tabs_status(monkeypatch):
    page = SimpleNamespace(status=Mock(), result_label=Mock(), progress=Mock(), scroll=Mock())
    window = SimpleNamespace(current_mode="Normal", status=Mock())
    owner = SimpleNamespace(page=page, app=window, output=None)
    callback = Mock()
    monkeypatch.setattr("ui_components.topology_workspace.QTimer.singleShot", callback)
    TopologyWorkspace._optimization_completed(owner, Result.fail("Invalid boundary conditions."))
    window.status.setText.assert_not_called()
    callback.assert_not_called()
    page.status.setText.assert_called_once_with("Invalid boundary conditions.")
