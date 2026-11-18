"""Exercise the lower-left Texture selection instruction."""
import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel
from source_behavior_fixtures import clean_widgets as clean_widgets
from services.texture.selection_constants import SELECTION_MODIFIER_INSTRUCTION_WIDTH
from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin

@pytest.mark.usefixtures("clean_widgets")
def test_selection_instruction_uses_the_shared_readable_width():
    host = MainWindowGeometryProjectMixin()
    host.preview_hint = QLabel()
    host._start_texture_selection_instruction()
    assert host.preview_hint.width() == SELECTION_MODIFIER_INSTRUCTION_WIDTH == 140
    assert host.preview_hint.alignment() & Qt.AlignmentFlag.AlignLeft
    host.preview_hint.ensurePolished()
    assert host.preview_hint.palette().color(host.preview_hint.foregroundRole()).name() == "#b91c1c"
    host._stop_texture_selection_instruction()
    assert host.preview_hint.maximumWidth() > 140
    assert host.preview_hint.alignment() == Qt.AlignmentFlag.AlignCenter


def _instruction_host():
    host = MainWindowGeometryProjectMixin()
    host.preview_hint = QLabel()
    host.current_language = "EN"
    return host


@pytest.mark.usefixtures("clean_widgets")
def test_instruction_survives_repeated_show_and_clear():
    """Showing and clearing the instruction repeatedly keeps a consistent state."""
    from services.texture.selection_constants import SELECTION_MODIFIER_INSTRUCTION_EN

    host = _instruction_host()
    for _ in range(3):
        host.show_texture_selection_instruction(SELECTION_MODIFIER_INSTRUCTION_EN)
        assert host.preview_hint.text() == SELECTION_MODIFIER_INSTRUCTION_EN
        assert host.preview_hint.width() == SELECTION_MODIFIER_INSTRUCTION_WIDTH
        assert host.preview_hint.alignment() & Qt.AlignmentFlag.AlignLeft
        host.show_texture_selection_instruction("")
        assert host.preview_hint.isHidden()
        assert host.preview_hint.maximumWidth() > SELECTION_MODIFIER_INSTRUCTION_WIDTH
        assert host.preview_hint.alignment() == Qt.AlignmentFlag.AlignCenter


@pytest.mark.usefixtures("clean_widgets")
def test_stopping_an_instruction_that_was_never_shown_is_safe():
    """Clearing first (no prior instruction, no legacy pulse timer) restores the normal hint."""
    host = _instruction_host()
    host._stop_texture_selection_instruction()
    assert not hasattr(host, "_texture_selection_hint_timer")
    assert host.preview_hint.alignment() == Qt.AlignmentFlag.AlignCenter
    assert "dashed" in host.preview_hint.styleSheet()


@pytest.mark.usefixtures("clean_widgets")
def test_turkish_instruction_is_translated():
    from services.texture.selection_constants import (
        SELECTION_MODIFIER_INSTRUCTION_EN,
        SELECTION_MODIFIER_INSTRUCTION_TR,
    )

    host = _instruction_host()
    host.current_language = "TR"
    host.show_texture_selection_instruction(SELECTION_MODIFIER_INSTRUCTION_EN)
    assert host.preview_hint.text() == SELECTION_MODIFIER_INSTRUCTION_TR
