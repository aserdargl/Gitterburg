from __future__ import annotations

from pathlib import Path
import unittest

from ui_components.language_update_helpers import TEXTURE_STUDIO_PATTERN_ITEMS


class LanguageUpdateHelpersTest(unittest.TestCase):
    """Regression tests for language update helper extraction."""

    def test_main_ui_delegates_repeated_language_sections(self) -> None:
        """Main UI must not own the extracted language update blocks."""
        source = Path("ui_components/main_window_language_audio_mixin.py").read_text(encoding="utf-8")
        self.assertIn("apply_sequential_region_language", source)
        self.assertIn("apply_texture_studio_language", source)
        self.assertIn("apply_mode_page_language", source)
        self.assertNotIn("Texture Studio specific translation", source)
        self.assertNotIn('tex_mode = "Texture Studio"', source)
        self.assertNotIn("sequential_groups = [", source)

    def test_texture_pattern_labels_are_single_source(self) -> None:
        """Texture pattern labels must be held in one helper source."""
        self.assertEqual("Perlin Noise", TEXTURE_STUDIO_PATTERN_ITEMS[False][0])
        self.assertEqual("Perlin Gurultusu", TEXTURE_STUDIO_PATTERN_ITEMS[True][0])


if __name__ == "__main__":
    unittest.main()
