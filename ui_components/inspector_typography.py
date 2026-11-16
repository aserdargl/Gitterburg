"""Minimum readable type size for the left inspector, including local styles."""

import re

from PySide6.QtWidgets import QWidget

INSPECTOR_MIN_FONT_PT = 10
_FONT_SIZE = re.compile(r"(font-size\s*:\s*)(\d+(?:\.\d+)?)\s*(px|pt)\b", re.IGNORECASE)


def font_points(widget: QWidget) -> float:
    """Resolve pixel-based fonts in points using the widget's current DPI."""
    font = widget.font()
    return font.pointSizeF() if font.pointSizeF() > 0 else font.pixelSize() * 72.0 / widget.logicalDpiY()


def enforce_inspector_font(widget: QWidget) -> None:
    """Raise small fonts without changing larger sizes, colors, or font families."""
    def minimum_size(match):
        size = float(match[2])
        points = size if match[3].lower() == "pt" else size * 72.0 / widget.logicalDpiY()
        return f"{match[1]}{INSPECTOR_MIN_FONT_PT}pt" if points < INSPECTOR_MIN_FONT_PT else match[0]

    style = widget.styleSheet()
    adjusted = _FONT_SIZE.sub(minimum_size, style)
    if adjusted != style:
        widget.setStyleSheet(adjusted)
    widget.ensurePolished()
    if font_points(widget) < INSPECTOR_MIN_FONT_PT - 0.01:
        widget.setStyleSheet(widget.styleSheet() + f"\nQWidget {{ font-size: {INSPECTOR_MIN_FONT_PT}pt; }}")
