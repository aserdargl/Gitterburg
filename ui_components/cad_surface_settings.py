"""Shared editable CAD surface tolerance inside the production menu."""

from PySide6.QtCore import QLocale
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QWidget, QWidgetAction

from services.cad_surface_constants import (
    CAD_SURFACE_FIELD_WIDTH, CAD_SURFACE_MENU_MARGINS, CAD_SURFACE_TOLERANCE_KEY,
    CAD_SURFACE_TOLERANCE_LABEL, CAD_SURFACE_TOLERANCE_PLACEHOLDER, CAD_SURFACE_TOLERANCE_TOOLTIP,
)


def add_cad_surface_settings(owner, menu):
    """Collect a user-selected target without assuming a physical tolerance."""
    widget = QWidget(menu)
    layout = QHBoxLayout(widget)
    layout.setContentsMargins(*CAD_SURFACE_MENU_MARGINS)
    layout.addWidget(QLabel(CAD_SURFACE_TOLERANCE_LABEL))
    editor = _tolerance_editor(owner, widget)
    layout.addWidget(editor)
    action = QWidgetAction(menu)
    action.setDefaultWidget(widget)
    menu.addSeparator()
    menu.addAction(action)
    owner.cad_surface_tolerance_input = editor


def _tolerance_editor(owner, parent):
    editor = QLineEdit(parent)
    editor.setObjectName(CAD_SURFACE_TOLERANCE_KEY)
    validator = QDoubleValidator(editor)
    validator.setLocale(QLocale.c())
    editor.setValidator(validator)
    editor.setFixedWidth(CAD_SURFACE_FIELD_WIDTH)
    editor.setPlaceholderText(CAD_SURFACE_TOLERANCE_PLACEHOLDER)
    editor.setToolTip(CAD_SURFACE_TOLERANCE_TOOLTIP)
    current = getattr(owner, CAD_SURFACE_TOLERANCE_KEY, None)
    editor.setText("" if current is None else str(current))
    editor.textChanged.connect(lambda text: _store_tolerance(owner, text))
    return editor


def _store_tolerance(owner, text):
    value, valid = QLocale.c().toDouble(text)
    setattr(owner, CAD_SURFACE_TOLERANCE_KEY, value if valid else None)
    schedule = getattr(owner, "_schedule_left_panel_state_save", None)
    if schedule is not None:
        schedule()
