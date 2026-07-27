"""Regression coverage for the Texture selection instruction banner."""

from pathlib import Path

from services.texture.selection_constants import SELECTION_MODIFIER_INSTRUCTION_WIDTH


def test_selection_instruction_uses_the_shared_readable_width() -> None:
    """The Ctrl and Shift hint must not restore its clipped fixed width."""
    source = (Path(__file__).resolve().parents[1] / "ui_components" / "main_window_geometry_project_mixin.py").read_text(encoding="utf-8")
    assert SELECTION_MODIFIER_INSTRUCTION_WIDTH == 380
    assert "setFixedWidth(SELECTION_MODIFIER_INSTRUCTION_WIDTH)" in source
    assert "setFixedWidth(210)" not in source

