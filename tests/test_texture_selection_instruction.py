"""Exercise the lower-left Texture selection instruction."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel
from source_behavior_fixtures import clean_widgets as clean_widgets
from services.texture.selection_constants import SELECTION_MODIFIER_INSTRUCTION_WIDTH
from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin

@pytest.mark.usefixtures("clean_widgets")
def test_selection_instruction_uses_the_shared_readable_width():
    host = MainWindowGeometryProjectMixin()
    host.preview_hint = QLabel()
    host._start_texture_selection_instruction()
    assert host.preview_hint.width() == SELECTION_MODIFIER_INSTRUCTION_WIDTH == 140
    assert host.preview_hint.alignment() & Qt.AlignLeft
    host.preview_hint.ensurePolished()
    assert host.preview_hint.palette().color(host.preview_hint.foregroundRole()).name() == "#b91c1c"
    host._stop_texture_selection_instruction()
    assert host.preview_hint.maximumWidth() > 140
    assert host.preview_hint.alignment() == Qt.AlignCenter
