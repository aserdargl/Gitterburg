"""Shared dropdown button for TPMS morphology selection."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QComboBox, QVBoxLayout, QWidget

from services.tpms_morphology import TPMS_PHASE_A, TPMS_PHASE_B, TPMS_SHEET, TPMS_SOLID, TPMS_SURFACE

ZERO_THICKNESS_SURFACE_LABEL = "Zero-Thickness Surface"
MORPHOLOGY_OPTIONS = (
    ("Sheet", TPMS_SHEET, TPMS_PHASE_A),
    ("Network A", TPMS_SOLID, TPMS_PHASE_A),
    ("Network B", TPMS_SOLID, TPMS_PHASE_B),
    (ZERO_THICKNESS_SURFACE_LABEL, TPMS_SURFACE, TPMS_PHASE_A),
)
MORPHOLOGY_TOOLTIPS = {
    "Sheet": "Material follows both sides of the TPMS midsurface.",
    "Network A": "Fill the first continuous labyrinth network.",
    "Network B": "Fill the complementary continuous labyrinth network.",
    ZERO_THICKNESS_SURFACE_LABEL: "Zero-thickness F=0 reference surface; not a printable solid by itself.",
}


class TpmsMorphologySelector(QWidget):
    """Expose Sheet, Network, and reference-surface choices in one menu button."""

    def __init__(
        self,
        morphology: str,
        phase: str,
        on_change: Callable[[str, str], None],
        combo: QComboBox,
    ) -> None:
        super().__init__()
        self._on_change = on_change
        self._combo = combo
        self._configure_combo()
        self._build_layout()
        self.set_selection(morphology, phase)

    @property
    def combo(self) -> QComboBox:
        """Expose the available options to the DoE parameter editor."""
        return self._combo

    def set_selection(self, morphology: str, phase: str) -> None:
        """Synchronize the visible selection without emitting a change."""
        selected = self._selection_key(morphology, phase)
        with QSignalBlocker(self._combo):
            self._combo.setCurrentText(selected)
        self._combo.setToolTip(MORPHOLOGY_TOOLTIPS[selected])

    def _configure_combo(self) -> None:
        self._combo.setProperty("popupTextPadding", 44)
        self._combo.clear()
        for label, morphology, phase in MORPHOLOGY_OPTIONS:
            self._combo.addItem(label, (morphology, phase))
            index = self._combo.count() - 1
            self._combo.setItemData(index, MORPHOLOGY_TOOLTIPS[label], Qt.ItemDataRole.ToolTipRole)
        self._combo.currentIndexChanged.connect(self._selection_changed)

    def _selection_changed(self, index: int) -> None:
        if index >= 0:
            self._select(*self._combo.itemData(index))

    def _build_layout(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._combo)

    def _select(self, morphology: str, phase: str) -> None:
        self.set_selection(morphology, phase)
        self._on_change(morphology, phase)

    @staticmethod
    def _selection_key(morphology: str, phase: str) -> str:
        if morphology == TPMS_SOLID:
            return "Network B" if phase == TPMS_PHASE_B else "Network A"
        if morphology == TPMS_SURFACE:
            return ZERO_THICKNESS_SURFACE_LABEL
        return "Sheet"
