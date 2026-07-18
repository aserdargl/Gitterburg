import re

from PySide6.QtGui import QColor, QPalette

from constants import (
    TOOLTIP_BACKGROUND,
    TOOLTIP_BORDER,
    TOOLTIP_BORDER_RADIUS_PX,
    TOOLTIP_FONT_SIZE_PT,
    TOOLTIP_OPACITY,
    TOOLTIP_PADDING,
    TOOLTIP_POPUP_PADDING,
    TOOLTIP_TEXT,
)


def tooltip_stylesheet_rule(selector: str = "QToolTip", padding: str = TOOLTIP_PADDING) -> str:
    """Return the shared readable tooltip stylesheet rule."""
    return (
        f"{selector} {{"
        f"background-color: {TOOLTIP_BACKGROUND}; "
        f"background: {TOOLTIP_BACKGROUND}; "
        f"color: {TOOLTIP_TEXT}; "
        f"border: 1px solid {TOOLTIP_BORDER}; "
        f"padding: {padding}; "
        f"border-radius: {TOOLTIP_BORDER_RADIUS_PX}px; "
        f"opacity: {TOOLTIP_OPACITY}; "
        "}"
    )


def tooltip_popup_stylesheet() -> str:
    """Return the shared stylesheet for custom QLabel tooltip popups."""
    base_rule = tooltip_stylesheet_rule("QLabel", TOOLTIP_POPUP_PADDING)
    return base_rule[:-1] + f"font-size: {TOOLTIP_FONT_SIZE_PT}pt; }}"


def merge_tooltip_stylesheet(app_style: str) -> str:
    """Replace old tooltip styling or append the shared readable rule."""
    tooltip_rule = tooltip_stylesheet_rule()
    if "QToolTip" in app_style:
        return re.sub(r"QToolTip\s*\{[^}]*\}", tooltip_rule, app_style)
    return (app_style + "\n" + tooltip_rule).strip()


def apply_tooltip_palette(palette: QPalette) -> QPalette:
    """Apply shared readable tooltip colors to every palette group."""
    for group in _tooltip_palette_groups():
        palette.setColor(group, QPalette.ColorRole.ToolTipBase, QColor(TOOLTIP_BACKGROUND))
        palette.setColor(group, QPalette.ColorRole.ToolTipText, QColor(TOOLTIP_TEXT))
        palette.setColor(group, QPalette.ColorRole.Window, QColor(TOOLTIP_BACKGROUND))
        palette.setColor(group, QPalette.ColorRole.WindowText, QColor(TOOLTIP_TEXT))
    return palette


def _tooltip_palette_groups() -> tuple[QPalette.ColorGroup, ...]:
    return (
        QPalette.ColorGroup.Active,
        QPalette.ColorGroup.Inactive,
        QPalette.ColorGroup.Disabled,
    )
