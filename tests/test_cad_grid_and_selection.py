"""Regression tests for adaptive CAD grid and sketch command selection."""

import unittest

from cad_workspace.command_availability import command_availability
from cad_workspace.constants import COMMAND_EXTRUDE
from cad_workspace.document import CadDocument
from cad_workspace.grid_layout import build_grid_layout
from cad_workspace.models import ProfileKind, SketchProfile


class CadGridAndSelectionTest(unittest.TestCase):
    """Protect the grid coverage and sketch-to-extrusion context paths."""

    def test_extrude_remains_available_for_any_finished_sketch(self) -> None:
        document = _finished_sketch_document()
        document.select_feature("plane:xy")
        self.assertTrue(command_availability(document.command_context())[COMMAND_EXTRUDE])
        document.select_feature(document.active_sketch_identifier())
        self.assertTrue(command_availability(document.command_context())[COMMAND_EXTRUDE])

    def test_adaptive_grid_covers_view_and_retiles_for_zoom(self) -> None:
        close = build_grid_layout((-10.0, 10.0, -5.0, 5.0), 1000)
        far = build_grid_layout((-100.0, 100.0, -50.0, 50.0), 1000)
        self.assertLess(close.spacing_mm, far.spacing_mm)
        _assert_covers(self, close, (-10.0, 10.0, -5.0, 5.0))
        _assert_covers(self, far, (-100.0, 100.0, -50.0, 50.0))


def _finished_sketch_document() -> CadDocument:
    document = CadDocument()
    document.start_sketch()
    document.set_profile(SketchProfile(ProfileKind.CIRCLE, (0.0, 0.0), (4.0, 0.0)))
    document.finish_sketch()
    return document


def _assert_covers(test, layout, bounds) -> None:
    x_min, x_max, y_min, y_max = bounds
    test.assertLessEqual(layout.x_coordinates[0], x_min)
    test.assertGreaterEqual(layout.x_coordinates[-1], x_max)
    test.assertLessEqual(layout.y_coordinates[0], y_min)
    test.assertGreaterEqual(layout.y_coordinates[-1], y_max)


if __name__ == "__main__":
    unittest.main()
