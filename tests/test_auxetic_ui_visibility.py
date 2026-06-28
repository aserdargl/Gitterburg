from __future__ import annotations

import unittest

from mode_catalog import MAIN_TABS, SUB_TABS
from services.cad_structure_modes import CAD_STRUCTURE_MODES
from services.custom_equation_catalog import CUSTOM_EQUATION_FAMILIES
from services.region_project_repository import region_project_from_dict
from services.structure_family_visibility import VISIBLE_INTERPHASE_LABELS, VISIBLE_REGION_FAMILIES, VISIBLE_STRUCTURE_FAMILIES, VISIBLE_STRUCTURE_LABELS


class AuxeticUiVisibilityTests(unittest.TestCase):
    """Ensure unvalidated auxetic structures cannot reappear in user selectors."""

    def test_auxetic_main_and_cad_tabs_are_absent(self) -> None:
        self.assertNotIn("auxetic", {tab_id for tab_id, _label in MAIN_TABS})
        self.assertNotIn("auxetic", SUB_TABS)
        self.assertNotIn("CAD Auxetic", CAD_STRUCTURE_MODES)

    def test_auxetic_family_is_absent_from_shared_selectors(self) -> None:
        self.assertNotIn("auxetic", VISIBLE_STRUCTURE_FAMILIES)
        self.assertNotIn("Auxetic", VISIBLE_STRUCTURE_LABELS)
        self.assertNotIn(("auxetic", "Auxetic"), VISIBLE_REGION_FAMILIES)
        self.assertNotIn("Auxetic", VISIBLE_INTERPHASE_LABELS)
        self.assertNotIn("auxetic", CUSTOM_EQUATION_FAMILIES)

    def test_legacy_region_project_cannot_restore_auxetic_selection(self) -> None:
        raw = {"regions": [{"name": "R1", "family": "auxetic"}], "transitions": [{"left": "R1", "right": "R2", "interphase_family": "auxetic"}]}
        project = region_project_from_dict(raw)
        self.assertEqual("solid", project.regions[0].family)
        self.assertEqual("solid", project.transitions[0].interphase_family)


if __name__ == "__main__":
    unittest.main()
