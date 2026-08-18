"""Settings dialog for one user-defined Render preset."""

from __future__ import annotations

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QColorDialog,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QPushButton,
    QVBoxLayout,
)

from services.render_preset_state import RenderPresetState

class RenderPresetSettingsDialog(QDialog):
    """Edit the two colors of one background gradient."""

    def __init__(self, preset: RenderPresetState, parent=None):
        super().__init__(parent)
        self._preset = preset
        self._color_buttons: dict[str, QPushButton] = {}
        self._build()

    def values(self) -> tuple[str, str]:
        """Return the selected bottom and top background colors."""
        return (
            self._button_color("bottom_color"),
            self._button_color("top_color"),
        )

    def _build(self) -> None:
        self.setWindowTitle("Background Settings")
        self.setMinimumWidth(360)
        layout = QVBoxLayout(self)
        layout.addWidget(self._color_group())
        layout.addWidget(self._dialog_buttons())

    def _color_group(self) -> QGroupBox:
        group = QGroupBox("Background Colors")
        form = QFormLayout(group)
        form.addRow("Bottom", self._color_button("bottom_color"))
        form.addRow("Top", self._color_button("top_color"))
        return group

    def _color_button(self, key: str) -> QPushButton:
        button = QPushButton()
        self._color_buttons[key] = button
        self._set_button_color(button, getattr(self._preset, key))
        button.clicked.connect(lambda: self._choose_color(key))
        return button

    def _choose_color(self, key: str) -> None:
        current = QColor(self._button_color(key))
        selected = QColorDialog.getColor(current, self, "Background Color")
        if selected.isValid():
            self._set_button_color(self._color_buttons[key], selected.name())

    @staticmethod
    def _set_button_color(button: QPushButton, color: str) -> None:
        button.setProperty("selectedColor", color)
        button.setText(color.upper())
        button.setStyleSheet(
            f"QPushButton {{ background:{color}; color:{_text_color(color)}; }}"
        )

    def _button_color(self, key: str) -> str:
        return str(self._color_buttons[key].property("selectedColor"))

    def _dialog_buttons(self) -> QDialogButtonBox:
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        return buttons


def _text_color(color: str) -> str:
    value = QColor(color)
    brightness = value.red() * 0.299 + value.green() * 0.587 + value.blue() * 0.114
    return "#111827" if brightness > 160 else "#FFFFFF"
