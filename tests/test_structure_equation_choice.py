from services.structure_equation_choice import (
    EQUATION_STRUCTURE_ITEM,
    is_equation_structure,
    items_with_equation_choice,
)
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QWidget

from ui_components.structure_equation_selection import sync_structure_equation_editor


def test_equation_choice_is_unique_and_last() -> None:
    """The removed button must not return as a duplicate dropdown entry."""
    items = items_with_equation_choice(["BCC", "Equation", "Gyroid"])

    assert items == ["BCC", "Gyroid", EQUATION_STRUCTURE_ITEM]


def test_equation_choice_detection_is_stable() -> None:
    """Selection state must tolerate harmless casing and surrounding spaces."""
    assert is_equation_structure(" equation ")
    assert not is_equation_structure("Gyroid")


def test_equation_selection_controls_editor_visibility() -> None:
    """Leaving Equation must hide its editor so the old button path cannot return."""
    _app = QApplication.instance() or QApplication([])
    editor = QPlainTextEdit()
    group = QWidget()

    sync_structure_equation_editor(EQUATION_STRUCTURE_ITEM, editor, group)
    assert editor.isEnabled() and not editor.isHidden() and not group.isHidden()

    sync_structure_equation_editor("BCC", editor, group)
    assert not editor.isEnabled() and editor.isHidden() and group.isHidden()
