"""Exercise readable tooltips for labels, inputs, and dropdowns."""
import pytest
from PyQt6.QtCore import QEvent
from PyQt6.QtGui import QPalette
from PyQt6.QtWidgets import QComboBox, QLabel, QLineEdit, QWidget
from source_behavior_fixtures import clean_widgets as clean_widgets
from tooltip_style import apply_tooltip_palette
from ui_components.app_bootstrap_components import ReadableToolTipFilter

@pytest.mark.usefixtures("clean_widgets")
@pytest.mark.parametrize("widget_type", [QLabel, QLineEdit, QComboBox])
def test_tooltip_filter_handles_all_widgets_not_only_labels(widget_type):
    owner = QWidget()
    widget = widget_type(owner)
    widget.setToolTip("Readable tooltip")
    event_filter = ReadableToolTipFilter(owner)
    assert event_filter.eventFilter(widget, QEvent(QEvent.Type.ToolTip))
    assert event_filter._popup.isVisible()
    assert event_filter._popup.text() == "Readable tooltip"
    event_filter.eventFilter(widget, QEvent(QEvent.Type.Leave))
    assert not event_filter._popup.isVisible()
    widget.setToolTip("")
    assert not event_filter.eventFilter(widget, QEvent(QEvent.Type.ToolTip))

def test_tooltip_palette_is_forced_to_light_readable_colors():
    palette = apply_tooltip_palette(QPalette())
    for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive, QPalette.ColorGroup.Disabled):
        assert palette.color(group, QPalette.ColorRole.ToolTipBase).name() == "#ffffff"
        assert palette.color(group, QPalette.ColorRole.ToolTipText).name() == "#000000"
