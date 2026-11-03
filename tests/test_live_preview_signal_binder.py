from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QSpinBox,
)

from source_behavior_fixtures import clean_widgets  # noqa: F401
from ui_components.live_preview_signal_binder import LivePreviewSignalBinder
from ui_components.main_window_generation_mixin import MainWindowGenerationMixin
from ui_components.region_studio_generation_mixin import RegionStudioGenerationMixin

pytestmark = pytest.mark.usefixtures("clean_widgets")


def test_main_window_live_preview_uses_binder():
    host = MainWindowGenerationMixin()
    host.live_preview_signal_binder = LivePreviewSignalBinder()
    host._track_live_preview_input = Mock()
    host.schedule_live_preview = Mock()
    host._bind_left_panel_state_save_widget = Mock()
    widget = QLineEdit()
    host.register_live_preview_widget(widget, "Normal")
    widget.setText("42")
    host._track_live_preview_input.assert_called_once_with("Normal", widget)
    host.schedule_live_preview.assert_called_once_with("Normal")
    host._bind_left_panel_state_save_widget.assert_called_once_with(widget)


def test_region_live_preview_uses_binder():
    host = RegionStudioGenerationMixin()
    host.app = SimpleNamespace(live_preview_signal_binder=LivePreviewSignalBinder())
    host._region_studio_schedule_single_region = Mock()
    widget = QSpinBox()
    control = {"region": "R1"}
    host._region_studio_connect_region_live_widget(widget, control)
    widget.setValue(4)
    host._region_studio_schedule_single_region.assert_called_once_with(control)


@pytest.mark.parametrize(
    "kind",
    [
        QLineEdit,
        QPlainTextEdit,
        QCheckBox,
        QPushButton,
        QSlider,
        QDoubleSpinBox,
        QSpinBox,
        QComboBox,
    ],
)
def test_binder_owns_supported_widget_signals(kind):
    widget = kind()
    if isinstance(widget, QPushButton):
        widget.setCheckable(True)
    if isinstance(widget, QComboBox):
        widget.addItems(["first", "second"])
    callback = Mock()
    LivePreviewSignalBinder().connect(widget, callback)
    if isinstance(widget, QLineEdit):
        widget.setText("changed")
    elif isinstance(widget, QPlainTextEdit):
        widget.setPlainText("changed")
    elif isinstance(widget, (QCheckBox, QPushButton)):
        widget.setChecked(True)
    elif isinstance(widget, QComboBox):
        widget.setCurrentIndex(1)
    else:
        widget.setValue(4)
    callback.assert_called_once_with()
