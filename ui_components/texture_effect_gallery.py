"""Square thumbnail selector for Texture Studio effects."""

from __future__ import annotations

from PyQt6.QtCore import QSize, Qt, pyqtSignal as Signal
from PyQt6.QtGui import QIcon, QImage, QPixmap
from PyQt6.QtWidgets import QButtonGroup, QGridLayout, QToolButton, QWidget

from services.texture.effect_thumbnail import build_effect_thumbnail
from ui_components.button_styles import texture_effect_button_style
from ui_components.texture_studio_constants import (
    TEXTURE_BUTTON_FONT_PX,
    TEXTURE_EFFECT_BUTTON_SIZE,
    TEXTURE_EFFECT_COLUMNS,
    TEXTURE_EFFECT_ICON_HEIGHT,
    TEXTURE_EFFECT_ICON_WIDTH,
)


class TextureEffectGallery(QWidget):
    """Expose texture effects as one exclusive thumbnail button group."""

    currentIndexChanged = Signal(int)

    def __init__(self, labels: tuple[str, ...], texture_types: tuple[str, ...], parent=None) -> None:
        super().__init__(parent)
        self._labels: tuple[str, ...] = ()
        self._types: tuple[str, ...] = ()
        self._buttons: list[QToolButton] = []
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._layout = QGridLayout(self)
        self._configure_layout()
        self._group.idClicked.connect(self._select_index)
        self.set_effects(labels, texture_types)

    def set_effects(self, labels: tuple[str, ...], texture_types: tuple[str, ...]) -> None:
        """Replace the visible gallery from one central effect catalog."""
        if tuple(labels) == self._labels and tuple(texture_types) == self._types:
            self.setCurrentIndex(0)
            return
        self._clear_buttons()
        self._labels, self._types = tuple(labels), tuple(texture_types)
        for index, (label, texture_type) in enumerate(zip(self._labels, self._types)):
            self._add_button(index, label, texture_type)
        display_order = sorted(range(len(self._types)), key=lambda index: self._types[index] == "custom")
        for button in self._buttons:
            self._layout.removeWidget(button)
        for position, index in enumerate(display_order):
            self._layout.addWidget(self._buttons[index], position // TEXTURE_EFFECT_COLUMNS, position % TEXTURE_EFFECT_COLUMNS)
        self.setCurrentIndex(0)

    def selected_type(self) -> str:
        """Return the canonical texture type owned by the active thumbnail."""
        index = self.currentIndex()
        return self._types[index] if 0 <= index < len(self._types) else ""

    def set_enabled_types(self, allowed: frozenset[str] | None) -> None:
        """Mute incompatible effects while preserving the gallery layout."""
        for label, kind, button in zip(self._labels, self._types, self._buttons):
            enabled = allowed is None or kind in allowed
            button.setEnabled(enabled)
            button.setToolTip(label if enabled else f"{label}: unavailable in Volume 3D")
        if allowed is not None and self.selected_type() not in allowed:
            index = next((i for i, kind in enumerate(self._types) if kind in allowed), None)
            if index is not None:
                self.setCurrentIndex(index)
                self.currentIndexChanged.emit(index)

    def currentIndex(self) -> int:
        """Return the selected thumbnail index for combo-compatible callers."""
        return self._group.checkedId()

    def currentText(self) -> str:
        """Return the selected label for combo-compatible callers."""
        index = self.currentIndex()
        return self._labels[index] if 0 <= index < len(self._labels) else ""

    def itemText(self, index: int) -> str:
        """Return one label for existing Texture visibility callbacks."""
        return self._labels[index] if 0 <= index < len(self._labels) else ""

    def setCurrentIndex(self, index: int) -> None:
        """Select one thumbnail without changing the gallery dimensions."""
        if not 0 <= index < len(self._buttons):
            return
        self._buttons[index].setChecked(True)
        self._sync_styles()

    def setCurrentText(self, label: str) -> None:
        """Restore a persisted effect label through the shared choice interface."""
        if label in self._labels:
            self.setCurrentIndex(self._labels.index(label))

    def _configure_layout(self) -> None:
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setHorizontalSpacing(4)
        self._layout.setVerticalSpacing(4)
        self._layout.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

    def _add_button(self, index: int, label: str, texture_type: str) -> None:
        button = QToolButton(self)
        button.setCheckable(True)
        button.setAccessibleName(label)
        button.setToolTip(label)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        button.setFixedSize(TEXTURE_EFFECT_BUTTON_SIZE, TEXTURE_EFFECT_BUTTON_SIZE)
        button.setIconSize(QSize(TEXTURE_EFFECT_ICON_WIDTH, TEXTURE_EFFECT_ICON_HEIGHT))
        if texture_type == "custom":
            button.setText("STL")
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        else:
            button.setIcon(_thumbnail_icon(texture_type))
        self._group.addButton(button, index)
        self._buttons.append(button)
        self._layout.addWidget(button, index // TEXTURE_EFFECT_COLUMNS, index % TEXTURE_EFFECT_COLUMNS)

    def _select_index(self, index: int) -> None:
        self._sync_styles()
        self.currentIndexChanged.emit(index)

    def _sync_styles(self) -> None:
        selected = self.currentIndex()
        for index, button in enumerate(self._buttons):
            button.setStyleSheet(
                texture_effect_button_style(
                    index == selected,
                    TEXTURE_BUTTON_FONT_PX,
                    custom=self._types[index] == "custom",
                )
            )

    def _clear_buttons(self) -> None:
        for button in self._buttons:
            self._group.removeButton(button)
            self._layout.removeWidget(button)
            button.hide()
            button.setParent(None)
            button.deleteLater()
        self._buttons.clear()


def _thumbnail_icon(texture_type: str) -> QIcon:
    pixels = build_effect_thumbnail(texture_type)
    height, width, _channels = pixels.shape
    image = QImage(pixels.data, width, height, width * 3, QImage.Format.Format_RGB888).copy()
    return QIcon(QPixmap.fromImage(image))
