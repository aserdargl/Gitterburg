from __future__ import annotations

from pathlib import Path
import unittest

from constants import AUXETIC_ITEMS, LATTICE_ITEMS, POROUS_ITEMS, TPMS_ITEMS
from mode_catalog import MAIN_TABS, SUB_TABS
from services.academic_notes import build_academic_notes_text
from services.advanced_porous_generators import ADVANCED_POROUS_MODES
from services.cad_structure_modes import CAD_STRUCTURE_MODE_DEFINITIONS
from services.equation_templates import EQUATION_TEMPLATES
from services.merge_methods import merge_method_options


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
        self.assertIn("Advanced Equation workspace", notes)
        self.assertIn("Current navigation modes:", notes)

    def test_academic_notes_include_all_builtin_structures(self) -> None:
        """Science notes must not return to a short sampled equation list."""
        notes = build_academic_notes_text()
        for name in [*TPMS_ITEMS, *LATTICE_ITEMS, *AUXETIC_ITEMS, *POROUS_ITEMS]:
            self.assertIn(name, notes)

    def test_academic_notes_include_current_methods_and_modes(self) -> None:
        """Science notes must track the real merge and navigation registries."""
        notes = build_academic_notes_text()
        for display_name in merge_method_options():
            self.assertIn(display_name, notes)
        for _tab_key, tab_title in MAIN_TABS:
            self.assertIn(tab_title, notes)
        for modes in SUB_TABS.values():
            for mode in modes:
                self.assertIn(mode, notes)

    def test_academic_notes_include_newer_generators_and_equation_types(self) -> None:
        """Science notes must describe advanced porous, CAD, and equation tools."""
        notes = build_academic_notes_text()
        for mode in ADVANCED_POROUS_MODES:
            self.assertIn(mode, notes)
        for mode in CAD_STRUCTURE_MODE_DEFINITIONS:
            self.assertIn(mode, notes)
        for equation_type in EQUATION_TEMPLATES:
            self.assertIn(equation_type, notes)
        self.assertIn("Texture Studio", notes)
        self.assertIn("3D Printing / FDM", notes)


if __name__ == "__main__":
    unittest.main()
