"""Viewport export retains its distinct camera command."""
from test_bottom_workbench_layout import window as window
from constants import VIEWPORT_EXPORT_DIALOG_TITLE


def test_viewport_export_button_uses_camera_icon_without_text_label(window):
    button = window.export_btn
    assert button.text() == ""
    assert not button.icon().isNull()
    assert button.toolTip() == VIEWPORT_EXPORT_DIALOG_TITLE
    assert button.isVisible()
    assert window.view_group.isAncestorOf(button)
    assert button.receivers("2clicked(bool)") > 0
    assert not hasattr(window, "visual_mesh_overlay_button")
    assert not hasattr(window, "subd_button")
