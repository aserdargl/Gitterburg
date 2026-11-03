"""Shared status text for the Texture Studio face selection count."""

from __future__ import annotations

SELECTED_FACES_LABEL_EN = "Selected Faces"
# "Secili Yuzey" with Turkish letters, kept as escapes so this module stays ASCII.
SELECTED_FACES_LABEL_TR = "Seçili Yüzey"


def selected_faces_status_text(count: int, language: str) -> str:
    """Return the status-bar text for ``count`` selected faces in ``language``."""
    label = SELECTED_FACES_LABEL_TR if language == "TR" else SELECTED_FACES_LABEL_EN
    return f"{label}: {count}"
