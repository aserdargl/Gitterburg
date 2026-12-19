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
            background: #FFFFFF; color: #202C3D;
            border: 1px solid #A5B3C4; border-radius: 0px; padding: 0px;
            selection-background-color: #E5F1FF; selection-color: #123F76;
            outline: none;
        }}
        {view_selector}::item {{
            background: transparent; color: #202C3D;
            border: none; border-left: 3px solid transparent;
            min-height: 22px; padding: 2px; margin: 0px; border-radius: 0px;
        }}
        {view_selector}::item:selected {{ border-left-color: #2563EB; background: #E5F1FF; color: #123F76; }}
        {view_selector}::item:disabled {{ color: #838D9A; }}
    """


def apply_dropdown_popup_style(combo) -> None:
    """Style the actual popup view and viewport, as in the reference app."""
    view = combo.view()
    style = standard_dropdown_popup_style("QAbstractItemView") + standard_dropdown_popup_style("QListView")
    if view.styleSheet() != style:
        view.setStyleSheet(style)
    palette = view.palette()
    for role, color in (
        (QPalette.ColorRole.Base, "#FFFFFF"),
        (QPalette.ColorRole.Text, "#202C3D"),
        (QPalette.ColorRole.Highlight, "#E5F1FF"),
        (QPalette.ColorRole.HighlightedText, "#123F76"),
    ):
        palette.setColor(role, QColor(color))
    view.setPalette(palette)
    view.viewport().setStyleSheet("background: #FFFFFF; border: none;")
    view.viewport().setAutoFillBackground(True)
    view.viewport().setPalette(palette)
