"""Shared GraphCalc popup presentation; closed controls keep their own style."""

from PySide6.QtGui import QColor, QPalette

from .form_controls import FORM_CONTROL_WIDTH

STANDARD_DROPDOWN_WIDTH = FORM_CONTROL_WIDTH
TPMS_STRUCTURE_DROPDOWN_WIDTH = 140
TPMS_STRUCTURE_DROPDOWN_PROPERTY = "tpmsStructureDropdown"


def standard_dropdown_popup_style(view_selector: str = "QComboBox QAbstractItemView") -> str:
    """Match Datenburg's compact list without inherited card spacing."""
    return f"""
        {view_selector} {{
            background: #F8FAFC; color: #111827;
            border: 1px solid #334155; border-radius: 0px; padding: 0px;
            selection-background-color: #E2E8F0; selection-color: #0F172A;
            outline: none;
        }}
        {view_selector}::item {{
            background: transparent; color: #111827;
            min-height: 17px; padding: 2px; margin: 0px; border-radius: 0px;
        }}
        {view_selector}::item:selected {{ background: #E2E8F0; color: #0F172A; }}
        {view_selector}::item:disabled {{ color: #94A3B8; }}
    """


def apply_dropdown_popup_style(combo) -> None:
    """Style the actual popup view and viewport, as in the reference app."""
    view = combo.view()
    style = standard_dropdown_popup_style("QAbstractItemView") + standard_dropdown_popup_style("QListView")
    if view.styleSheet() != style:
        view.setStyleSheet(style)
    palette = view.palette()
    for role, color in (
        (QPalette.ColorRole.Base, "#F8FAFC"),
        (QPalette.ColorRole.Text, "#111827"),
        (QPalette.ColorRole.Highlight, "#E2E8F0"),
        (QPalette.ColorRole.HighlightedText, "#0F172A"),
    ):
        palette.setColor(role, QColor(color))
    view.setPalette(palette)
    view.viewport().setStyleSheet("background: #F8FAFC; border: none;")
    view.viewport().setAutoFillBackground(True)
    view.viewport().setPalette(palette)
