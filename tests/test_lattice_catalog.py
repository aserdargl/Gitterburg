import unittest

from constants import LATTICE_ITEMS, LATTICE_STRUT_ITEMS
from services.lattice_variant_constants import LATTICE_VARIANTS
from services.structure_item_catalog import lattice_items, structure_items_for_family


class LatticeCatalogTest(unittest.TestCase):
    """Protect the shared topology and form catalogs."""

    def test_every_lattice_catalog_uses_unsuffixed_topology_names(self) -> None:
        """Strut and Sheet must select a form without duplicating topology names."""
        catalogs = (LATTICE_ITEMS, LATTICE_STRUT_ITEMS, lattice_items(), structure_items_for_family("lattice"))
        for catalog in catalogs:
            self.assertFalse(any(name.endswith((" (Strut)", " (Sheet)")) for name in catalog))

    def test_shared_form_catalog_contains_strut_and_sheet(self) -> None:
        """Desktop and browser must consume one stable form catalog."""
        self.assertEqual(("Strut", "Sheet"), LATTICE_VARIANTS)


if __name__ == "__main__":
    unittest.main()
