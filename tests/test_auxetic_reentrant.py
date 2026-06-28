from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np

from constants import AUXETIC_ITEMS
from core.auxetic_reentrant import reentrant_honeycomb_field
from core.libraries import AUXETIC_FUNCTIONS, auxetic_library
from services.model_value_validator import validate_model_values


class AuxeticReentrantTests(unittest.TestCase):
    """Protect the canonical re-entrant geometry from legacy fallbacks."""

    def test_catalog_contains_only_validated_geometry(self) -> None:
        self.assertEqual(["Re-entrant Honeycomb"], AUXETIC_ITEMS)
        self.assertEqual({"Re-entrant Honeycomb"}, set(AUXETIC_FUNCTIONS))

    def test_field_is_extruded_and_periodic(self) -> None:
        axis = np.linspace(0.0, 2.0 * np.pi, 17)
        x, y, z = np.meshgrid(axis, axis, np.array([0.0, 1.0]), indexing="ij")
        field = reentrant_honeycomb_field(x, y, z)
        np.testing.assert_allclose(field[:, :, 0], field[:, :, 1])
        np.testing.assert_allclose(field[0], field[-1], atol=1e-6)

    def test_angle_changes_geometry(self) -> None:
        axis = np.linspace(0.0, 2.0 * np.pi, 21)
        x, y, z = np.meshgrid(axis, axis, axis[:2], indexing="ij")
        self.assertFalse(np.allclose(reentrant_honeycomb_field(x, y, z, 50.0), reentrant_honeycomb_field(x, y, z, 75.0)))

    def test_angle_is_limited_to_supported_geometry(self) -> None:
        axis = np.linspace(0.0, 2.0 * np.pi, 9)
        x, y, z = np.meshgrid(axis, axis, axis[:2], indexing="ij")
        np.testing.assert_allclose(reentrant_honeycomb_field(x, y, z, 20.0), reentrant_honeycomb_field(x, y, z, 50.0))
        np.testing.assert_allclose(reentrant_honeycomb_field(x, y, z, 90.0), reentrant_honeycomb_field(x, y, z, 75.0))

    def test_unknown_name_cannot_restore_legacy_equation(self) -> None:
        axis = np.linspace(0.0, 2.0 * np.pi, 9)
        x, y, z = np.meshgrid(axis, axis, axis, indexing="ij")
        expected = auxetic_library("Re-entrant Honeycomb", x, y, z)
        np.testing.assert_allclose(expected, auxetic_library("Chiral", x, y, z))
        source = Path("core/libraries.py").read_text(encoding="utf-8")
        self.assertNotIn('"Chiral": lambda', source)
        self.assertNotIn('"ReEntrant": lambda', source)

    def test_generation_rejects_angle_outside_supported_range(self) -> None:
        values = {"length": 5.0, "width": 5.0, "height": 5.0, "mesh": 0.2, "cell": 1.0, "density": 30.0, "boundary": "Cuboid", "auxetic_angle": 49.0}
        with self.assertRaisesRegex(ValueError, "between 50 and 75"):
            validate_model_values("Auxetic", values)


if __name__ == "__main__":
    unittest.main()
