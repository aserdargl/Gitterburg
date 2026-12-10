"""Exercise the View and Display controls in the real main window."""
from itertools import combinations

import pytest
from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QApplication, QPushButton

from test_bottom_workbench_layout import window as window
from constants import VIEWPORT_EXPORT_DIALOG_TITLE


def test_viewport_export_button_uses_camera_icon_without_text_label(window):
    button = window.export_btn
    assert button.text() == ""
    assert not button.icon().isNull()
    assert button.toolTip() == VIEWPORT_EXPORT_DIALOG_TITLE
    assert button.isVisible()
    assert window.render_group.isAncestorOf(button)
    assert button.receivers("2clicked(bool)") > 0
    assert not hasattr(window, "visual_mesh_overlay_button")
    assert not hasattr(window, "subd_button")


def test_all_view_buttons_have_renderable_icons_and_accessible_labels(window):
    view_group_buttons = window.view_group.findChildren(QPushButton)
    # The labeled Perspective toggle is the only text button in View.
    assert window.perspective_button in view_group_buttons
    assert window.perspective_button.text() == "Perspective"
    buttons = [button for button in view_group_buttons if button is not window.perspective_button]
    assert len(buttons) == len(window.view_buttons) + 2
    render_buttons = window.render_group.findChildren(QPushButton)
    for button in buttons + render_buttons:
        assert button.text() == ""
        assert not button.icon().pixmap(button.iconSize()).isNull()
        assert button.toolTip()
        assert button.accessibleName()


@pytest.mark.parametrize("size", [(1360, 880), (1120, 700)])
def test_display_selection_keeps_each_button_separate(window, size):
    group = window.display_group
    buttons = group.findChildren(QPushButton)
    toggles = [button for button in buttons if button.isCheckable()]

    def bounds():
        return [button.rect().translated(button.mapTo(group, button.rect().topLeft())) for button in buttons]

    old_size = window.size()
    old_states = [(button, button.isEnabled(), button.isChecked()) for button in toggles]
    try:
        window.resize(*size)
        QApplication.processEvents()
        initial = bounds()
        assert len(initial) == 6
        assert len({rect.left() for rect in initial}) == 1
        assert [rect.top() for rect in initial] == sorted({rect.top() for rect in initial})
        assert all(button.visibleRegion().contains(button.rect()) for button in buttons)
        assert window.render_button.visibleRegion().contains(window.render_button.rect())
        for button in toggles:
            with QSignalBlocker(button):
                button.setEnabled(True)
                button.setChecked(True)
        QApplication.processEvents()
        assert bounds() == initial
        for first, second in combinations(initial, 2):
            assert not first.adjusted(-1, -1, 1, 1).intersects(second)
        assert all(group.rect().contains(rect.adjusted(-2, -1, 2, 3)) for rect in initial)
    finally:
        for button, enabled, checked in old_states:
            with QSignalBlocker(button):
                button.setChecked(checked)
                button.setEnabled(enabled)
        window.resize(old_size)
