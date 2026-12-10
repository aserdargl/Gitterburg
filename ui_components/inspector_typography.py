"""Minimum readable type size for the left inspector, including local styles."""

import re

from PySide6.QtWidgets import QWidget

from .gui_slices import drain_slices

INSPECTOR_MIN_FONT_PT = 10
_MIN_FONT_RULE = f"\nQWidget {{ font-size: {INSPECTOR_MIN_FONT_PT}pt; }}"
_FONT_SIZE = re.compile(r"(font-size\s*:\s*)(\d+(?:\.\d+)?)\s*(px|pt)\b", re.IGNORECASE)


def font_points(widget: QWidget) -> float:
    """Resolve pixel-based fonts in points using the widget's current DPI."""
    font = widget.font()
    return font.pointSizeF() if font.pointSizeF() > 0 else font.pixelSize() * 72.0 / widget.logicalDpiY()


def enforce_inspector_font(widget: QWidget) -> None:
    """Raise small fonts without changing larger sizes, colors, or font families."""
    # Navigation normalization must keep the final inspector size instead of
    # lowering it and making this event-driven enforcer restyle it again.
    widget._gitterburg_inspector_min_font_pt = INSPECTOR_MIN_FONT_PT
    adjusted = minimum_font_stylesheet(widget)
    if adjusted != widget.styleSheet():
        widget.setStyleSheet(adjusted)
    widget.ensurePolished()
    # Append the minimum-size rule once. Re-appending it on every inspector
    # sync grew the stylesheet without bound and each setStyleSheet triggered
    # another sync, keeping the UI thread busy even while idle.
    if _MIN_FONT_RULE not in widget.styleSheet() and font_points(widget) < INSPECTOR_MIN_FONT_PT - 0.01:
        style = widget.styleSheet()
        # Qt accepts bare declarations or selector rules, but not a mixture.
        # Without wrapping a declaration-only style, the minimum font rule is
        # ignored and every descendant needs its own expensive stylesheet.
        if style.strip() and "{" not in style:
            style = "QWidget { " + style + " }"
        widget.setStyleSheet(style + _MIN_FONT_RULE)


def prepare_inspector_fonts(root: QWidget) -> None:
    """Correct local rules before polishing the containing widget tree."""
    drain_slices(prepare_inspector_font_steps(root))


def prepare_inspector_font_steps(root: QWidget):
    for widget in (root, *root.findChildren(QWidget)):
        adjusted = minimum_font_stylesheet(widget)
        if adjusted != widget.styleSheet():
            widget.setStyleSheet(adjusted)
        yield


def minimum_font_stylesheet(widget: QWidget, style: str | None = None) -> str:
    def minimum_size(match):
        size = float(match[2])
        points = size if match[3].lower() == "pt" else size * 72.0 / widget.logicalDpiY()
        return f"{match[1]}{INSPECTOR_MIN_FONT_PT}pt" if points < INSPECTOR_MIN_FONT_PT else match[0]

    return _FONT_SIZE.sub(minimum_size, widget.styleSheet() if style is None else style)
