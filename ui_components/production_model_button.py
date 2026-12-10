"""Persistent generation format selector beside Generate."""

from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import QMenu, QPushButton
from ui_components.cad_surface_settings import add_cad_surface_settings
from ui_components.command_bar import set_command_format_label

from services.production_model_constants import CAD_SUPPORT_NOTICE
from services.generation_format import (
    GENERATION_FORMAT_KEY, GENERATION_FORMATS,
    generation_backend, normalized_generation_format,
)


def build_production_model_button(owner) -> QPushButton:
    """Create one format selector shared by every generation page."""
    button = QPushButton()
    menu, group = QMenu(button), QActionGroup(button)
    group.setExclusive(True)
    button.setObjectName("generationFormatButton")
    selected = normalized_generation_format(getattr(owner, GENERATION_FORMAT_KEY, None))
    _add_choices(menu, group, selected)
    add_cad_surface_settings(owner, menu)
    group.triggered.connect(lambda action: _select(owner, button, action.data(), persist=True))
    button.setMenu(menu)
    _select(owner, button, selected)
    return button


def _add_choices(menu, group, selected):
    for format_name in GENERATION_FORMATS:
        action = menu.addAction(format_name)
        action.setCheckable(True)
        action.setChecked(format_name == selected)
        action.setData(format_name)
        group.addAction(action)


def _select(owner, button, value, persist=False):
    selected = normalized_generation_format(value)
    owner.generation_format = selected
    owner.production_model = generation_backend(selected)
    set_command_format_label(button, selected)
    button.setToolTip(f"Generate geometry for {selected} output.\n" + CAD_SUPPORT_NOTICE)
    for action in button.menu().actions():
        if action.isCheckable():
            action.setChecked(action.data() == selected)
    if persist:
        save = getattr(owner, "_save_left_panel_state", None)
        if save is not None:
            save()


def restore_generation_settings(owner, state: dict) -> None:
    """Restore saved format and tolerance without writing preferences."""
    from services.generation_format import GENERATION_SETTINGS_KEY
    from services.cad_surface_constants import CAD_SURFACE_TOLERANCE_KEY
    from services.cad_surface_settings import cad_surface_tolerance

    settings = state.get(GENERATION_SETTINGS_KEY, {})
    settings = settings if isinstance(settings, dict) else {}
    value = settings.get(GENERATION_FORMAT_KEY)
    button = getattr(owner, "production_model_btn", None)
    if button is not None:
        _select(owner, button, value)
    else:
        owner.generation_format = normalized_generation_format(value)
        owner.production_model = generation_backend(value)
    result = cad_surface_tolerance(settings)
    tolerance = result.value if result.is_success else None
    setattr(owner, CAD_SURFACE_TOLERANCE_KEY, tolerance)
    editor = getattr(owner, "cad_surface_tolerance_input", None)
    if editor is not None:
        editor.setText("" if tolerance is None else str(tolerance))
