"""Generic right clicks fall through unless a feature owns the menu."""
import pytest
from PyQt6.QtCore import QEvent, QPointF, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QWidget
from source_behavior_fixtures import clean_widgets as clean_widgets
from ui_components.ui_edit_inspector_mixin import UiEditInspectorMixin

class Host(UiEditInspectorMixin, QWidget):
    def _is_ui_edit_control(self, obj):
        return False

@pytest.mark.usefixtures("clean_widgets")
def test_right_click_falls_through_when_no_feature_override_handles_it():
    host = Host()
    target = QWidget(host)
    event = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(2, 2), QPointF(2, 2),
                        Qt.MouseButton.RightButton, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier)
    for enabled in (False, True):
        host.ui_edit_mode_enabled = enabled
        assert not host.eventFilter(target, event)
        assert target.actions() == []
    calls = []
    host._handle_ui_edit_context_menu_override = lambda obj, pos: calls.append((obj, pos)) or True
    assert host.eventFilter(target, event)
    assert calls == [(target, event.globalPosition().toPoint())]

def test_removed_menu_labels_and_paths_do_not_return():
    from ui_components.ui_edit_mixin import UiEditMixin
    for name in ("_show_ui_edit_context_menu", "_open_ui_edit_inspector", "_open_ui_edit_advanced", "export_ui_edit_changes"):
        assert not hasattr(UiEditMixin, name)
        assert not hasattr(UiEditInspectorMixin, name)
