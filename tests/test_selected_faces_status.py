"""Both on_selection_changed implementations share one status formatter."""

from __future__ import annotations

import pytest

from services.texture.selection_status import selected_faces_status_text
from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin
from ui_components.texture_selection_mixin import TextureSelectionMixin

EXPECTED = {
    ("EN", 0): "Selected Faces: 0",
    ("EN", 7): "Selected Faces: 7",
    ("TR", 0): "Seçili Yüzey: 0",
    ("TR", 7): "Seçili Yüzey: 7",
}


class _Status:
    def __init__(self) -> None:
        self.text = None

    def setText(self, text: str) -> None:  # noqa: N802 - Qt-compatible name
        self.text = text


@pytest.mark.parametrize(("language", "count"), sorted(EXPECTED))
def test_formatter_text(language, count):
    assert selected_faces_status_text(count, language) == EXPECTED[(language, count)]


@pytest.mark.parametrize("host_class", [MainWindowGeometryProjectMixin, TextureSelectionMixin])
@pytest.mark.parametrize(("language", "count"), sorted(EXPECTED))
def test_both_hosts_report_the_same_status(host_class, language, count):
    host = host_class()
    host.status = _Status()
    host.current_language = language
    host.on_selection_changed(count)
    assert host.status.text == EXPECTED[(language, count)]


def test_app_dispatch_still_resolves_to_the_geometry_project_mixin():
    """The MRO winner is unchanged; both bodies now produce identical text anyway."""
    from main_ui import GitterburgApp

    owner = next(cls for cls in GitterburgApp.__mro__ if "on_selection_changed" in vars(cls))
    assert owner is MainWindowGeometryProjectMixin
