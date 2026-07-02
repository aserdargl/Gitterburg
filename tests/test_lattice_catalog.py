import unittest

from constants import LATTICE_ITEMS, LATTICE_STRUT_ITEMS
from core.jit_kernels import JIT_LATTICE_FUNCTIONS
from core.libraries import LATTICE_EQUATIONS, LATTICE_FUNCTIONS
from services.structure_item_catalog import lattice_items, structure_items_for_family


REMOVED_SHEET_ITEMS = {
    "BCC (Sheet)",
    "FCC (Sheet)",
    "Octet Truss (Sheet)",
    "Cubic (Sheet)",
    "Diamond Lattice",
    "Kelvin",
    "Primitive",
}

REMOVED_STRUT_LABELS = {
    "BCC (Strut)",
    "FCC (Strut)",
    "Octet Truss (Strut)",
    "Cubic (Strut)",
}


class LatticeCatalogTest(unittest.TestCase):
    def test_sheet_structures_are_absent_from_all_lattice_catalogs(self) -> None:
        """Removed sheet structures must not return through a lattice catalog."""
        catalogs = (
            LATTICE_ITEMS,
            LATTICE_STRUT_ITEMS,
            lattice_items(),
            structure_items_for_family("lattice"),
        )

        for catalog in catalogs:
            self.assertTrue(REMOVED_SHEET_ITEMS.isdisjoint(catalog))

    def test_sheet_structures_have_no_lattice_generation_fallback(self) -> None:
        """Removed sheet structures must have no lattice evaluation entry."""
        generation_catalogs = (
            LATTICE_FUNCTIONS,
            LATTICE_EQUATIONS,
            JIT_LATTICE_FUNCTIONS,
        )

        for catalog in generation_catalogs:
            self.assertTrue(REMOVED_SHEET_ITEMS.isdisjoint(catalog))

    def test_strut_suffix_does_not_return_through_any_catalog(self) -> None:
        """Removed Strut labels must not return through UI or generation catalogs."""
        catalogs = (
            LATTICE_ITEMS,
            LATTICE_STRUT_ITEMS,
            lattice_items(),
            structure_items_for_family("lattice"),
            LATTICE_FUNCTIONS,
            LATTICE_EQUATIONS,
        )

        for catalog in catalogs:
            self.assertTrue(REMOVED_STRUT_LABELS.isdisjoint(catalog))


if __name__ == "__main__":
    unittest.main()
