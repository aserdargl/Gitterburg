from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QPushButton

from ui_components.button_factory import make_axis_toggle_button, make_multiple_sample_button
from ui_components.compact_button_tooltips import set_color_picker_purpose


def _application() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_axis_and_sample_factories_add_tooltips() -> None:
    """Compact factory buttons must retain their shared descriptions."""
    _application()
    assert make_axis_toggle_button("X", False).toolTip() == "Select the X axis."
    assert make_multiple_sample_button("S1").toolTip() == "Select sample S1."


def test_icon_only_button_gets_tooltip_and_accessible_name() -> None:
    """Icon-only controls must expose the same purpose to mouse and assistive UI."""
    _application()
    button = QPushButton()
    button.setIcon(QIcon())
    set_color_picker_purpose(button, "mesh")
    assert button.toolTip() == "Choose the mesh color."
    assert button.accessibleName() == button.toolTip()

