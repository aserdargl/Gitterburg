from __future__ import annotations

import unittest

from mode_catalog import MAIN_TABS, SUB_TABS
from services.cad_structure_modes import CAD_STRUCTURE_MODES
from services.custom_equation_catalog import CUSTOM_EQUATION_FAMILIES
from services.region_project_repository import region_project_from_dict
from services.structure_family_visibility import VISIBLE_INTERPHASE_LABELS, VISIBLE_REGION_FAMILIES, VISIBLE_STRUCTURE_FAMILIES, VISIBLE_STRUCTURE_LABELS


class AuxeticUiVisibilityTests(unittest.TestCase):
    """Ensure the re-enabled auxetic family remains available everywhere."""

    def test_auxetic_main_and_cad_tabs_are_available(self) -> None:
        self.assertIn("auxetic", {tab_id for tab_id, _label in MAIN_TABS})
        self.assertIn("auxetic", SUB_TABS)
        self.assertIn("CAD Auxetic", CAD_STRUCTURE_MODES)

    def test_auxetic_family_is_available_from_shared_selectors(self) -> None:
        self.assertIn("auxetic", VISIBLE_STRUCTURE_FAMILIES)
        self.assertIn("Auxetic", VISIBLE_STRUCTURE_LABELS)
        self.assertIn(("auxetic", "Auxetic"), VISIBLE_REGION_FAMILIES)
        self.assertIn("Auxetic", VISIBLE_INTERPHASE_LABELS)
        self.assertIn("auxetic", CUSTOM_EQUATION_FAMILIES)

    def test_legacy_region_project_restores_auxetic_selection(self) -> None:
        raw = {"regions": [{"name": "R1", "family": "auxetic"}], "transitions": [{"left": "R1", "right": "R2", "interphase_family": "auxetic"}]}
        project = region_project_from_dict(raw)
        self.assertEqual("auxetic", project.regions[0].family)
        self.assertEqual("auxetic", project.transitions[0].interphase_family)


if __name__ == "__main__":
    unittest.main()
