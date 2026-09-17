"""Shared color styling for sequential structure cards."""

from PySide6.QtGui import QColor

from constants import C_BORDER


def _hybrid_card_background(builder, color: str) -> str:
    qcolor = QColor(color if color else "#FFFFFF")
    if not qcolor.isValid():
        qcolor = QColor("#FFFFFF")
    alpha = int(max(0, min(120, int(getattr(builder.app, "hybrid_card_alpha", 62)))))
    return f"rgba({qcolor.red()}, {qcolor.green()}, {qcolor.blue()}, {alpha})"


def _hybrid_card_border(color: str) -> str:
    qcolor = QColor(color if color else C_BORDER)
    if not qcolor.isValid():
        qcolor = QColor(C_BORDER)
    return qcolor.darker(150).name()

def _hybrid_card_style(builder, color: str) -> str:
    return (
        f"QFrame#HybridStructureCard {{ background: {_hybrid_card_background(builder, color)}; "
        f"border: 1px solid {_hybrid_card_border(color)}; border-radius: 6px; }}"
        "QFrame#HybridStructureCard QLabel { color: #000000; }"
        "QFrame#HybridStructureCard QLineEdit { color: #000000; }"
    )

def _apply_hybrid_structure_card_color(builder, widget: dict, color: str) -> None:
    frame = widget.get("frame")
    if frame is not None:
        frame.setStyleSheet(_hybrid_card_style(builder, color))
    chip = widget.get("color_chip")
    if chip is not None:
        qcolor = QColor(color if color else "#FFFFFF")
        if not qcolor.isValid():
            qcolor = QColor("#FFFFFF")
        chip.setProperty("structure_color", qcolor.name())
        chip.setStyleSheet(widget.get("color_chip_style", lambda c: "")(qcolor.name()))
    widget["color"] = color

