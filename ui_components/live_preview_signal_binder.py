from __future__ import annotations

from collections.abc import Callable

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

LivePreviewCallback = Callable[[], None]


class LivePreviewSignalBinder:
    """Connects supported input widget changes to live preview callbacks."""

    def connect(self, widget: object, callback: LivePreviewCallback) -> None:
        """Connect widget change signals to the callback when supported."""
        if widget is None:
            return
        if self._connect_text_widget(widget, callback):
            return
        if self._connect_toggle_widget(widget, callback):
            return
        if self._connect_numeric_widget(widget, callback):
            return
        self._connect_combo_widget(widget, callback)

    def _connect_text_widget(self, widget: object, callback: LivePreviewCallback) -> bool:
        if isinstance(widget, QLineEdit):
            widget.textChanged.connect(lambda _text: callback())
            return True
        if isinstance(widget, QPlainTextEdit):
            widget.textChanged.connect(callback)
            return True
        return False

    def _connect_toggle_widget(self, widget: object, callback: LivePreviewCallback) -> bool:
        if isinstance(widget, QCheckBox):
            widget.toggled.connect(lambda _checked: callback())
            return True
        if isinstance(widget, QPushButton) and widget.isCheckable():
            widget.toggled.connect(lambda _checked: callback())
            return True
        return False

    def _connect_numeric_widget(self, widget: object, callback: LivePreviewCallback) -> bool:
        if isinstance(widget, QSlider):
            widget.valueChanged.connect(lambda _value: callback())
            return True
        if isinstance(widget, (QDoubleSpinBox, QSpinBox)):
            widget.valueChanged.connect(lambda _value: callback())
            return True
        return False

    def _connect_combo_widget(self, widget: object, callback: LivePreviewCallback) -> None:
        if isinstance(widget, QComboBox):
            widget.currentTextChanged.connect(lambda _text: callback())
