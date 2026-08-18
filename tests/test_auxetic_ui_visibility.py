from __future__ import annotations

import unittest

from mode_catalog import MAIN_TABS, SUB_TABS
from services.application_edition_policy import resolve_main_tab
from services.custom_equation_catalog import CUSTOM_EQUATION_FAMILIES
from services.region_project_repository import region_project_from_dict
from services.structure_family_visibility import VISIBLE_INTERPHASE_LABELS, VISIBLE_REGION_FAMILIES, VISIBLE_STRUCTURE_FAMILIES, VISIBLE_STRUCTURE_LABELS


class AuxeticRemovalTests(unittest.TestCase):
    """Ensure removed Auxetic paths cannot return through shared catalogs."""

    def test_auxetic_main_tab_and_mode_are_absent(self) -> None:
        self.assertNotIn("auxetic", {tab_id for tab_id, _label in MAIN_TABS})
        self.assertNotIn("auxetic", SUB_TABS)
        self.assertNotIn("Auxetic", {mode for modes in SUB_TABS.values() for mode in modes})
        self.assertEqual("lattice", resolve_main_tab("auxetic", SUB_TABS))

    def test_auxetic_family_is_absent_from_shared_selectors(self) -> None:
        self.assertNotIn("auxetic", VISIBLE_STRUCTURE_FAMILIES)
        self.assertNotIn("Auxetic", VISIBLE_STRUCTURE_LABELS)
        self.assertNotIn(("auxetic", "Auxetic"), VISIBLE_REGION_FAMILIES)
        self.assertNotIn("Auxetic", VISIBLE_INTERPHASE_LABELS)
        self.assertNotIn("auxetic", CUSTOM_EQUATION_FAMILIES)

    def test_legacy_region_project_does_not_restore_auxetic_selection(self) -> None:
        raw = {"regions": [{"name": "R1", "family": "auxetic"}], "transitions": [{"left": "R1", "right": "R2", "interphase_family": "auxetic"}]}
        project = region_project_from_dict(raw)
        self.assertEqual("solid", project.regions[0].family)
        self.assertEqual("solid", project.transitions[0].interphase_family)


if __name__ == "__main__":
    unittest.main()
