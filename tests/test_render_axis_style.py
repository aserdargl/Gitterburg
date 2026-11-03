import unittest
from pathlib import Path

from constants import (
    COMPARE_AXIS_LABEL_SIZE,
    COMPARE_AXIS_TEXT_SCALE,
    COMPARE_AXIS_TITLE_ITALIC,
    COMPARE_AXIS_TITLE_SIZE,
    RENDER_AXIS_LABEL_SIZE,
    RENDER_AXIS_TEXT_SCALE,
    RENDER_AXIS_TITLE_ITALIC,
    RENDER_AXIS_TITLE_SIZE,
)


ROOT = Path(__file__).resolve().parents[1]


class RenderAxisStyleTest(unittest.TestCase):
    """Regression checks for exported viewport axis text styling."""

    def test_main_viewport_axis_titles_are_compact_and_upright(self) -> None:
        """Main viewport axes must not restore oversized italic X/Y/Z titles."""
        self.assertLessEqual(RENDER_AXIS_TEXT_SCALE, 0.60)
        self.assertLessEqual(RENDER_AXIS_LABEL_SIZE, 0.011)
        self.assertLessEqual(RENDER_AXIS_TITLE_SIZE, 0.013)
        self.assertEqual(0, RENDER_AXIS_TITLE_ITALIC)

    def test_compare_export_axis_titles_are_compact_and_upright(self) -> None:
        """Vedo figure export axes must not restore oversized italic X/Y/Z titles."""
        self.assertLessEqual(COMPARE_AXIS_TEXT_SCALE, 0.65)
        self.assertLessEqual(COMPARE_AXIS_LABEL_SIZE, 0.012)
        self.assertLessEqual(COMPARE_AXIS_TITLE_SIZE, 0.014)
        self.assertEqual(0, COMPARE_AXIS_TITLE_ITALIC)

    def test_axis_factories_use_shared_italic_constants(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from ui_components.render_camera_scene_mixin import RenderCameraSceneMixin
        from ui_components.compare_camera_export_mixin import CompareCameraExportMixin

        mesh = object()
        main_axes, compare_axes = Mock(return_value="main"), Mock(return_value="compare")
        self.assertEqual("main", RenderCameraSceneMixin._make_numbered_axes(SimpleNamespace(Axes=main_axes), mesh))
        with patch("ui_components.compare_camera_export_mixin.vedo_module", return_value=SimpleNamespace(Axes=compare_axes)):
            self.assertEqual("compare", CompareCameraExportMixin._make_numbered_axes(mesh))
        for axis in "xyz":
            self.assertEqual(RENDER_AXIS_TITLE_ITALIC, main_axes.call_args.kwargs[f"{axis}title_italic"])
            self.assertEqual(COMPARE_AXIS_TITLE_ITALIC, compare_axes.call_args.kwargs[f"{axis}title_italic"])
        self.assertIs(mesh, main_axes.call_args.args[0])
        self.assertIs(mesh, compare_axes.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
