"""Shared dropdown button for TPMS morphology selection."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QMenu, QToolButton, QVBoxLayout, QWidget

from services.tpms_morphology import TPMS_PHASE_A, TPMS_PHASE_B, TPMS_SHEET, TPMS_SOLID, TPMS_SURFACE
from ui_components.button_styles import tpms_morphology_menu_button_style

MORPHOLOGY_BUTTON_HEIGHT = 24
MORPHOLOGY_BUTTON_MIN_WIDTH = 92
MORPHOLOGY_OPTIONS = (
    ("Sheet", TPMS_SHEET, TPMS_PHASE_A),
    ("Network A", TPMS_SOLID, TPMS_PHASE_A),
    ("Network B", TPMS_SOLID, TPMS_PHASE_B),
    ("Reference Surface", TPMS_SURFACE, TPMS_PHASE_A),
)
MORPHOLOGY_TOOLTIPS = {
    "Sheet": "Material follows both sides of the TPMS midsurface.",
    "Network A": "Fill the first continuous labyrinth network.",
    "Network B": "Fill the complementary continuous labyrinth network.",
    "Reference Surface": "Zero-thickness F=0 reference surface; not a printable solid by itself.",
}


class TpmsMorphologySelector(QWidget):
    """Expose Sheet, Network, and reference-surface choices in one menu button."""

    def __init__(
        self,
        morphology: str,
        phase: str,
        on_change: Callable[[str, str], None],
        _label_column_width: int,
        _row_spacing: int,
    ) -> None:
        super().__init__()
        self._on_change = on_change
        self._action_group = QActionGroup(self)
        self._action_group.setExclusive(True)
        self._actions = self._create_actions()
        self._button = self._create_button()
        self._build_layout()
        self.set_selection(morphology, phase)

    def set_selection(self, morphology: str, phase: str) -> None:
        """Synchronize the visible selection without emitting a change."""
        selected = self._selection_key(morphology, phase)
        for key, action in self._actions.items():
            action.setChecked(key == selected)
        self._button.setText(selected)
        self._button.setToolTip(MORPHOLOGY_TOOLTIPS[selected])

    def _create_actions(self) -> dict[str, QAction]:
        actions = {}
        for label, morphology, phase in MORPHOLOGY_OPTIONS:
            action = QAction(label, self, checkable=True)
            action.setToolTip(MORPHOLOGY_TOOLTIPS[label])
            action.triggered.connect(lambda _checked=False, m=morphology, p=phase: self._select(m, p))
            self._action_group.addAction(action)
            actions[label] = action
        return actions

    def _create_button(self) -> QToolButton:
        button = QToolButton()
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        button.setFixedHeight(MORPHOLOGY_BUTTON_HEIGHT)
        button.setMinimumWidth(MORPHOLOGY_BUTTON_MIN_WIDTH)
        button.setStyleSheet(tpms_morphology_menu_button_style())
        menu = QMenu(button)
        menu.addActions(list(self._actions.values()))
        button.setMenu(menu)
        return button

    def _build_layout(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._button)

    def _select(self, morphology: str, phase: str) -> None:
        self.set_selection(morphology, phase)
        self._on_change(morphology, phase)

    @staticmethod
    def _selection_key(morphology: str, phase: str) -> str:
        if morphology == TPMS_SOLID:
            return "Network B" if phase == TPMS_PHASE_B else "Network A"
        if morphology == TPMS_SURFACE:
            return "Reference Surface"
        return "Sheet"
