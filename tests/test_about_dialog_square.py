from __future__ import annotations

import unittest
from pathlib import Path

from PySide6.QtCore import QRect

from ui_components.app_bootstrap_components import centered_square_crop_rect

ROOT = Path(__file__).resolve().parents[1]
ABOUT_SOURCE = ROOT / "ui_components" / "main_window_language_audio_mixin.py"
BOOTSTRAP_SOURCE = ROOT / "ui_components" / "app_bootstrap_components.py"


class AboutDialogSquareTest(unittest.TestCase):
    """Regression checks for the About dialog aspect policy."""

    def test_about_uses_square_dialog(self) -> None:
        """About should open from a dedicated square dialog helper."""
        source = ABOUT_SOURCE.read_text(encoding="utf-8")
        self.assertIn("def show_about(self) -> None:", source)
        self.assertIn("SquareDialog(", source)
        self.assertIn("ABOUT_DIALOG_INITIAL_SIDE", source)
        self.assertIn("ABOUT_DIALOG_MIN_SIDE", source)

    def test_about_old_ratio_logic_removed(self) -> None:
        """Old aspect-ratio-based height math should not remain in About dialog."""
        source = ABOUT_SOURCE.read_text(encoding="utf-8")
        self.assertNotIn("aspect_ratio = about_image.width() / about_image.height()", source)
        self.assertNotIn("round(680 / aspect_ratio)", source)
        self.assertNotIn("setMinimumSize(360, round(360 / aspect_ratio))", source)

    def test_about_mail_area_is_mapped_after_square_crop(self) -> None:
        """About hotspot should stay valid after applying center square crop."""
        source = BOOTSTRAP_SOURCE.read_text(encoding="utf-8")
        self.assertIn("class AboutImageLabel", source)
        crop = centered_square_crop_rect(1352, 1163)
        self.assertEqual((crop.x(), crop.y(), crop.width(), crop.height()), (94, 0, 1163, 1163))
        original_hotspot = QRect(455, 575, 445, 45)
        mapped = original_hotspot.intersected(crop)
        mapped.translate(-crop.x(), -crop.y())
        self.assertEqual((mapped.x(), mapped.y(), mapped.width(), mapped.height()), (361, 575, 445, 45))


if __name__ == "__main__":
    unittest.main()
