"""Live VTK checks for adaptive CAD grid and sketch picking."""

from __future__ import annotations

import pytest

import unittest

from PySide6.QtWidgets import QApplication

from cad_workspace.cad_viewport import CadViewport
from cad_workspace.constants import SKETCH_SELECTED_COLOR, SKETCH_SELECTED_LINE_WIDTH
from cad_workspace.models import ProfileKind, SketchProfile


pytestmark = pytest.mark.vtk_render

class CadViewportInteractionTest(unittest.TestCase):
    """Verify camera-driven grid updates and committed-profile picking."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.viewport = CadViewport(object(), object())
        self.viewport.resize(900, 650)
        self.viewport.show()
        self.app.processEvents()

    def tearDown(self) -> None:
        self.viewport.finalize()
        self.viewport.close()
        self.app.processEvents()

    def test_grid_retiles_after_camera_zoom(self) -> None:
        initial = self.viewport._grid_signature
        self.viewport.renderer.GetActiveCamera().Zoom(4.0)
        self.viewport._render()
        self.assertNotEqual(initial, self.viewport._grid_signature)
        self.assertTrue(self.viewport.grid_actor.GetVisibility())

    def test_committed_sketch_is_mouse_pickable_and_highlighted(self) -> None:
        profile = SketchProfile(ProfileKind.RECTANGLE, (-20.0, -10.0), (20.0, 10.0))
        self.viewport.show_profile(profile)
        selected: list[bool] = []
        self.viewport.sketch_selected.connect(lambda: selected.append(True))
        self.viewport._on_left_press(_EventSource(_profile_display_point(self.viewport)), None)
        self.assertEqual([True], selected)
        self.viewport.set_sketch_selected(True)
        self.assertEqual(SKETCH_SELECTED_COLOR, self.viewport.sketch_actor.GetProperty().GetColor())
        self.assertEqual(SKETCH_SELECTED_LINE_WIDTH, self.viewport.sketch_actor.GetProperty().GetLineWidth())


class _EventSource:
    def __init__(self, display: tuple[int, int]) -> None:
        self._display = display

    def GetEventPosition(self) -> tuple[int, int]:
        return self._display


def _profile_display_point(viewport: CadViewport) -> tuple[int, int]:
    renderer = viewport.renderer
    renderer.SetWorldPoint(0.0, 10.0, 0.03, 1.0)
    renderer.WorldToDisplay()
    x, y, _depth = renderer.GetDisplayPoint()
    return round(x), round(y)


if __name__ == "__main__":
    unittest.main()
