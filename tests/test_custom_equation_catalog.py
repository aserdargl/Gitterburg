from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from services.custom_equation_catalog import (
    custom_equation_items_for_family,
    get_custom_equation,
    load_custom_equations,
    save_custom_equation,
)


class CustomEquationCatalogTest(unittest.TestCase):
    """Regression tests for saved user equation catalog behavior."""

    def test_save_and_load_custom_equation(self) -> None:
        """A named custom equation should round-trip in its selected family."""
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "catalog.json"
            result = save_custom_equation("My Field", "tpms", "X + Y", "A = 1", state_file)
            self.assertTrue(result.ok)
            item = get_custom_equation("tpms", "My Field", state_file)
            self.assertIsNotNone(item)
            self.assertEqual("X + Y", item.equation)
            self.assertEqual("A = 1", item.parameters)

    def test_built_in_name_is_rejected(self) -> None:
        """User entries must not shadow built-in structure names."""
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "catalog.json"
            result = save_custom_equation("Gyroid", "tpms", "X + Y", "", state_file)
            self.assertFalse(result.ok)
            self.assertEqual([], load_custom_equations("tpms", state_file))

    def test_legacy_tpms_alias_name_is_rejected(self) -> None:
        """Removed TPMS aliases must not return as saved custom entries."""
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "catalog.json"
            result = save_custom_equation("BCC", "tpms", "X + Y", "", state_file)
            self.assertFalse(result.ok)
            self.assertEqual([], load_custom_equations("tpms", state_file))

    def test_legacy_tpms_alias_name_is_not_relisted(self) -> None:
        """Existing saved aliases should stay hidden from TPMS selectors."""
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "catalog.json"
            save_custom_equation("Saved Field", "tpms", "X + Y", "", state_file)
            state_file.write_text(
                '{"version": 1, "items": ['
                '{"name": "BCC", "family": "tpms", "equation": "X", "parameters": ""},'
                '{"name": "Saved Field", "family": "tpms", "equation": "X + Y", "parameters": ""}'
                ']}',
                encoding="utf-8",
            )
            items = custom_equation_items_for_family("tpms", ["Gyroid"], state_file)
            self.assertEqual(["Gyroid", "Saved Field"], items)

    def test_custom_name_is_added_after_built_ins(self) -> None:
        """Saved names should extend, not replace, built-in family items."""
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "catalog.json"
            save_custom_equation("My Lattice", "lattice", "X - Z", "", state_file)
            items = custom_equation_items_for_family("lattice", ["BCC"], state_file)
            self.assertEqual(["BCC", "My Lattice"], items)


if __name__ == "__main__":
    unittest.main()
