"""Shared exclusive production-model menu beside Output."""

from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import QMenu, QPushButton
from ui_components.cad_surface_settings import add_cad_surface_settings

from services.production_model_constants import (
    CAD_SUPPORT_NOTICE, MESH_PRODUCTION, PRODUCTION_BUTTON_TEXT, PRODUCTION_BUTTON_LABELS,
    PRODUCTION_MODEL_ITEMS, PRODUCTION_TOOLTIP,
)


def build_production_model_button(owner) -> QPushButton:
    """Create one backend selector shared by every generation page."""
    button = QPushButton()
    menu, group = QMenu(button), QActionGroup(button)
    group.setExclusive(True)
    selected = getattr(owner, "production_model", MESH_PRODUCTION)
    _add_choices(menu, group, selected)
    add_cad_surface_settings(owner, menu)
    group.triggered.connect(lambda action: _select(owner, button, action.data(), action.text()))
    button.setMenu(menu)
    _select(owner, button, selected, dict(PRODUCTION_MODEL_ITEMS)[selected])
    return button


def _add_choices(menu, group, selected):
    for backend, label in PRODUCTION_MODEL_ITEMS:
        action = menu.addAction(label)
        action.setCheckable(True)
        action.setChecked(backend == selected)
        action.setData(backend)
        group.addAction(action)


def _select(owner, button, backend, label):
    owner.production_model = backend
    button.setText(PRODUCTION_BUTTON_TEXT.format(label=PRODUCTION_BUTTON_LABELS[backend]))
    button.setToolTip(PRODUCTION_TOOLTIP.format(label=label) + "\n" + CAD_SUPPORT_NOTICE)
