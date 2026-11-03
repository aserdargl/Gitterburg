"""Command sizing settles while continuing to respond to text and resize."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QHBoxLayout, QPushButton

from ui_components.command_bar import CommandBar, command_button_width
from ui_components.command_bar_constants import COMMAND_BUTTON_PROPERTY, COMMAND_WIDTH_PROPERTY


def test_command_layout_settles_and_updates():
    """A stationary bar must stop generating LayoutRequest events."""
    app = QApplication.instance() or QApplication([])
    bar = CommandBar()
    layout = QHBoxLayout(bar)
    button = QPushButton("Generate")
    button.setProperty(COMMAND_BUTTON_PROPERTY, True)
    button.setProperty(COMMAND_WIDTH_PROPERTY, 100)
    layout.addWidget(button)
    bar.resize(1120, 60)
    events = []
    original = bar._fit_commands

    def observed_fit():
        events.append(True)
        original()

    bar._fit_commands = observed_fit
    try:
        bar.show()
        QTest.qWait(100)
        events.clear()
        QTest.qWait(100)
        assert len(events) < 5
        button.setText("Generate the selected model")
        app.sendEvent(bar, QEvent(QEvent.Type.LayoutRequest))
        assert button.width() == command_button_width(button, False)
        bar.resize(800, 60)
        QTest.qWait(100)
        assert button.property("commandCompact") is True
        assert button.width() == command_button_width(button, True)
    finally:
        bar.close()
        bar.deleteLater()
        app.processEvents()
