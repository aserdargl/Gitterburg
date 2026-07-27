from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox

from services.structure_item_catalog import structure_item_tooltip


def apply_structure_item_tooltips(combo: QComboBox) -> None:
    """Attach expanded structure names to abbreviated combo-box items."""
    if not hasattr(combo, "setItemData"):
        return
    for index in range(combo.count()):
        tooltip = structure_item_tooltip(combo.itemText(index))
        combo.setItemData(index, tooltip, Qt.ItemDataRole.ToolTipRole)
    combo.setToolTip(structure_item_tooltip(combo.currentText()))
    if not combo.property("structure_tooltip_bound"):
        combo.currentTextChanged.connect(
            lambda text: combo.setToolTip(structure_item_tooltip(text))
        )
        combo.setProperty("structure_tooltip_bound", True)
