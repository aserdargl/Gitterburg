from __future__ import annotations

from services.structure_equation_choice import is_equation_structure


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
    editor.setStyleSheet("background-color: white;" if selected else "")
    if group is not None:
        group.setVisible(selected)
    if variant is not None:
        variant.setEnabled(not selected)
