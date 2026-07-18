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
        """Both axis factories must use the central italic-off constants."""
        main_source = (ROOT / "ui_components" / "render_camera_scene_mixin.py").read_text(encoding="utf-8")
        compare_source = (ROOT / "ui_components" / "compare_camera_export_mixin.py").read_text(encoding="utf-8")

        for axis in ("x", "y", "z"):
            self.assertIn(f"{axis}title_italic=RENDER_AXIS_TITLE_ITALIC", main_source)
            self.assertIn(f"{axis}title_italic=COMPARE_AXIS_TITLE_ITALIC", compare_source)


if __name__ == "__main__":
    unittest.main()
