from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
from services.window_size_state import bind_window_size_state

from .custom_widgets import _NoScrollSlider
from constants import (
    MATTE_CONTROL_CLOSE_HEIGHT,
    MATTE_CONTROL_CLOSE_LABEL,
    MATTE_CONTROL_CLOSE_WIDTH,
    MATTE_CONTROL_DIALOG_TITLE,
    MATTE_CONTROL_LABEL_WIDTH,
    MATTE_CONTROL_MARGIN,
    MATTE_CONTROL_MIN_HEIGHT,
    MATTE_CONTROL_MIN_WIDTH,
    MATTE_CONTROL_SPACING,
    MATTE_CONTROL_STRENGTH_LABEL,
    MATTE_CONTROL_VALUE_WIDTH,
    MATTE_STRENGTH_DEFAULT,
    MATTE_STRENGTH_MAX,
    MATTE_STRENGTH_MIN,
    WINDOW_GEOMETRY_KEY_MATTE_CONTROL_DIALOG,
)


class MatteControlDialog(QDialog):
    """Normal window for quick matte strength control."""

    def __init__(self, app) -> None:
        super().__init__(app)
        self.app = app
        self.setWindowTitle(MATTE_CONTROL_DIALOG_TITLE)
        self.setMinimumWidth(MATTE_CONTROL_MIN_WIDTH)
        self.setMinimumHeight(MATTE_CONTROL_MIN_HEIGHT)
        bind_window_size_state(self, WINDOW_GEOMETRY_KEY_MATTE_CONTROL_DIALOG)
        self._build_layout()

    def _build_layout(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(MATTE_CONTROL_MARGIN, MATTE_CONTROL_MARGIN, MATTE_CONTROL_MARGIN, MATTE_CONTROL_MARGIN)
        layout.setSpacing(MATTE_CONTROL_SPACING)
        layout.addLayout(self._build_slider_row())
        layout.addLayout(self._build_action_row())

    def _build_slider_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        strength_label = QLabel(MATTE_CONTROL_STRENGTH_LABEL)
        strength_label.setFixedWidth(MATTE_CONTROL_LABEL_WIDTH)
        row.addWidget(strength_label)
        self.slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(MATTE_STRENGTH_MIN, MATTE_STRENGTH_MAX)
        self.slider.valueChanged.connect(self._on_slider_changed)
        self.value_label = QLabel(str(MATTE_STRENGTH_DEFAULT))
        self.value_label.setFixedWidth(MATTE_CONTROL_VALUE_WIDTH)
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.slider, 1)
        row.addWidget(self.value_label)
        return row

    def _build_action_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addStretch()
        close_button = QPushButton(MATTE_CONTROL_CLOSE_LABEL)
        close_button.setFixedSize(MATTE_CONTROL_CLOSE_WIDTH, MATTE_CONTROL_CLOSE_HEIGHT)
        close_button.clicked.connect(self.close)
        row.addWidget(close_button)
        return row

    def _on_slider_changed(self, value: int) -> None:
        self.value_label.setText(str(value))
        self.app.on_matte_strength_changed(value)

    def sync_from_app(self) -> None:
        """Refresh dialog controls from the current application state."""
        value = int(getattr(self.app, "matte_strength", MATTE_STRENGTH_DEFAULT))
        self.slider.blockSignals(True)
        self.slider.setValue(value)
        self.slider.blockSignals(False)
        self.value_label.setText(str(value))
