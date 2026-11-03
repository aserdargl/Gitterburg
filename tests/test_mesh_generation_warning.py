from unittest.mock import Mock

import pytest
from constants import MESH_EXPENSIVE_WARNING_POINT_THRESHOLD
from services.mesh_auto_spacing_constants import (
    AUTO_MESH_ACTIVE_KEY,
    AUTO_MESH_ESTIMATED_POINTS_KEY,
)
from ui_components.main_window_generation_mixin import MainWindowGenerationMixin
from ui_components.status_notification_model import StatusSeverity


@pytest.mark.parametrize(
    "auto,preview,points,warning",
    [
        (True, False, MESH_EXPENSIVE_WARNING_POINT_THRESHOLD + 1, True),
        (True, True, MESH_EXPENSIVE_WARNING_POINT_THRESHOLD + 1, False),
        (False, False, MESH_EXPENSIVE_WARNING_POINT_THRESHOLD + 1, False),
        (True, False, 1, False),
    ],
)
def test_expensive_auto_mesh_uses_status_notification_without_confirmation(
    auto, preview, points, warning
):
    host = MainWindowGenerationMixin()
    host.publish_status_notification = Mock()
    host._remember_expensive_mesh_warning(
        {
            "mesh": 0.1,
            AUTO_MESH_ACTIVE_KEY: auto,
            AUTO_MESH_ESTIMATED_POINTS_KEY: points,
        },
        preview,
    )
    host.publish_status_notification.assert_not_called()
    host._publish_pending_auto_mesh_warning()
    if warning:
        host.publish_status_notification.assert_called_once()
        message, severity = host.publish_status_notification.call_args.args
        assert message and "Continue?" not in message
        assert severity == StatusSeverity.WARNING
    else:
        host.publish_status_notification.assert_not_called()
    host.publish_status_notification.reset_mock()
    host._publish_pending_auto_mesh_warning()
    host.publish_status_notification.assert_not_called()
