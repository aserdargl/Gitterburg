"""Truss page entry point and family-specific editor action."""

from PySide6.QtWidgets import QPushButton
from constants import CUSTOM_STRUT_EDIT_BUTTON_TEXT, CUSTOM_STRUT_ITEM
from ui_components.custom_strut_editor_dialog import show_custom_strut_editor


class TrussPageMixin:
    def _add_custom_strut_editor_button(self, layout, mode: str) -> None:
        if self._family_for_mode(mode) != "lattice":
            return
        combo = self.app.inputs[f"{mode}_type"]
        button = QPushButton(CUSTOM_STRUT_EDIT_BUTTON_TEXT)
        button.clicked.connect(lambda: show_custom_strut_editor(self.app))
        button.setVisible(combo.currentText() == CUSTOM_STRUT_ITEM)
        combo.currentTextChanged.connect(
            lambda text: button.setVisible(text == CUSTOM_STRUT_ITEM)
        )
        layout.addWidget(button)



def page_steps(owner, mode, prepared=None):
    """Build Truss through the shared structure form and sequential pipeline."""
    from modules.structures.pages import family_page_steps

    return (yield from family_page_steps(owner, mode, prepared))
