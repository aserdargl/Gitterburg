"""Shared icon selector for TPMS morphology and solid phase."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QPushButton, QWidget

from resources import image_asset_path
from services.tpms_morphology import TPMS_MORPHOLOGIES, TPMS_PHASE_A, TPMS_PHASE_B, TPMS_SOLID
from ui_components.button_styles import tpms_morphology_icon_button_style, tpms_phase_button_style
from ui_components.icon_button_constants import (
    COORDINATE_ICON_BUTTON_SIZE,
    COORDINATE_ICON_SIZE,
    COORDINATE_SELECTOR_SPACING,
)

MORPHOLOGY_LABEL = "Morphology"
PHASE_BUTTON_WIDTH = 62
PHASE_BUTTON_HEIGHT = 24
MORPHOLOGY_ICONS = {
    "Surface": "tpms_surface.png",
    "Sheet": "tpms_sheet.png",
    "Solid": "tpms_solid.png",
}
MORPHOLOGY_TOOLTIPS = {
    "Surface": "Surface: extract the zero-thickness F=0 isosurface.",
    "Sheet": "Sheet: create material around both sides of the surface.",
    "Solid": "Solid: fill one continuous labyrinth phase.",
}


class TpmsMorphologySelector(QWidget):
    """Display exclusive icon buttons for TPMS morphology and solid phase."""

    def __init__(
        self,
        morphology: str,
        phase: str,
        on_change: Callable[[str, str], None],
        label_column_width: int,
        row_spacing: int,
    ) -> None:
        super().__init__()
        self._on_change = on_change
        self._label_column_width = label_column_width
        self._row_spacing = row_spacing
        self._button_group = QButtonGroup(self)
        self._button_group.setExclusive(True)
        self._morphology_buttons = self._create_buttons()
        self._phase_button = self._create_phase_button()
        self._build_layout()
        self.set_selection(morphology, phase)

    def set_selection(self, morphology: str, phase: str) -> None:
        """Synchronize icon and phase states without emitting a change."""
        for label, button in self._morphology_buttons.items():
            button.setChecked(label == morphology)
        self._phase_button.setText(phase)
        self._set_phase_visibility(morphology == TPMS_SOLID)
        self._refresh_styles()

    def _create_buttons(self) -> dict[str, QPushButton]:
        buttons = {label: self._create_morphology_button(label) for label in TPMS_MORPHOLOGIES}
        for label, button in buttons.items():
            self._button_group.addButton(button)
            button.clicked.connect(lambda _checked=False, value=label: self._selection_changed(value))
        return buttons

    def _create_morphology_button(self, label: str) -> QPushButton:
        button = QPushButton()
        button.setCheckable(True)
        button.setFixedSize(COORDINATE_ICON_BUTTON_SIZE, COORDINATE_ICON_BUTTON_SIZE)
        button.setIcon(QIcon(str(image_asset_path(MORPHOLOGY_ICONS[label]))))
        button.setIconSize(QSize(COORDINATE_ICON_SIZE, COORDINATE_ICON_SIZE))
        button.setToolTip(MORPHOLOGY_TOOLTIPS[label])
        button.setAccessibleName(label)
        return button

    def _create_phase_button(self) -> QPushButton:
        button = QPushButton(TPMS_PHASE_A)
        button.setFixedSize(PHASE_BUTTON_WIDTH, PHASE_BUTTON_HEIGHT)
        button.setToolTip("Switch the filled Solid network between Phase A and Phase B.")
        button.clicked.connect(self._phase_clicked)
        return button

    def _build_layout(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(self._row_spacing)
        self._label = QLabel(MORPHOLOGY_LABEL)
        self._label.setMinimumWidth(self._label_column_width)
        layout.addWidget(self._label)
        layout.addWidget(self._build_icon_strip())
        layout.addStretch()

    def _build_icon_strip(self) -> QWidget:
        strip = QWidget()
        layout = QHBoxLayout(strip)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(COORDINATE_SELECTOR_SPACING)
        for button in self._morphology_buttons.values():
            layout.addWidget(button)
        layout.addWidget(self._phase_button)
        layout.addStretch()
        return strip

    def _selection_changed(self, morphology: str) -> None:
        self._set_phase_visibility(morphology == TPMS_SOLID)
        self._refresh_styles()
        self._on_change(morphology, self._phase_button.text())

    def _phase_clicked(self) -> None:
        phase = TPMS_PHASE_B if self._phase_button.text() == TPMS_PHASE_A else TPMS_PHASE_A
        self._phase_button.setText(phase)
        self._on_change(TPMS_SOLID, phase)

    def _set_phase_visibility(self, visible: bool) -> None:
        self._phase_button.setVisible(visible)

    def _refresh_styles(self) -> None:
        for button in self._morphology_buttons.values():
            button.setStyleSheet(tpms_morphology_icon_button_style(button.isChecked()))
        self._phase_button.setStyleSheet(tpms_phase_button_style())
