from __future__ import annotations

from services.structure_equation_choice import is_equation_structure
from .inspector_typography import _MIN_FONT_RULE


def sync_structure_equation_editor(
    structure_name: object,
    editor,
    group=None,
    variant=None,
) -> None:
    """Synchronize equation-owned controls with one structure selection."""
    if editor is None:
        return
    selected = is_equation_structure(structure_name)
    editor.setEnabled(selected)
    editor.setVisible(selected)
    style = "background-color: white;" if selected else ""
    # The inspector adds this rule after the semantic editor style. Retain it
    # so unchanged selections do not restart font enforcement and layout.
    if _MIN_FONT_RULE in editor.styleSheet():
        style += _MIN_FONT_RULE
    if editor.styleSheet() != style:
        editor.setStyleSheet(style)
    if group is not None:
        group.setVisible(selected)
    if variant is not None:
        variant.setEnabled(not selected)
