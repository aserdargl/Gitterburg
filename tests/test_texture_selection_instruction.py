"""Regression coverage for the Texture selection instruction banner."""

from pathlib import Path

from services.texture.selection_constants import SELECTION_MODIFIER_INSTRUCTION_WIDTH


def test_selection_instruction_uses_the_shared_readable_width() -> None:
    """The compact Ctrl+Click hint must remain anchored at the lower-left."""
    source = (Path(__file__).resolve().parents[1] / "ui_components" / "main_window_geometry_project_mixin.py").read_text(encoding="utf-8")
    assert SELECTION_MODIFIER_INSTRUCTION_WIDTH == 140
    assert "setFixedWidth(SELECTION_MODIFIER_INSTRUCTION_WIDTH)" in source
    assert "#B91C1C" in source
    assert "AlignLeft" in source
