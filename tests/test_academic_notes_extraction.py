from __future__ import annotations

from pathlib import Path
import unittest

from services.academic_notes import build_academic_notes_text


class AcademicNotesExtractionTest(unittest.TestCase):
    """Regression tests for the extracted Science dialog content builder."""

    def test_main_ui_uses_academic_notes_service(self) -> None:
        """Main UI must not rebuild academic notes locally."""
        main_source = Path("ui_components/main_window_language_audio_mixin.py").read_text(encoding="utf-8")
        self.assertIn("build_academic_notes_text()", main_source)
        self.assertNotIn("def _build_academics_text", main_source)
        self.assertNotIn("def _academic_merge_methods_text", main_source)
        self.assertNotIn("def _academic_structure_equations_text", main_source)

    def test_academic_notes_keep_expected_sections(self) -> None:
        """Academic notes must keep the core Science dialog sections."""
        notes = build_academic_notes_text()
        self.assertIn("LATTICE DESIGNER - ACADEMIC NOTES", notes)
        self.assertIn("Merge methods:", notes)
        self.assertIn("Structure families and equations", notes)


if __name__ == "__main__":
    unittest.main()
