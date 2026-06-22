from __future__ import annotations

import unittest

from services.mesh_spacing import mesh_spacing_from_mm, normalized_mesh_spacing


class MeshSpacingUnitsTest(unittest.TestCase):
    """Regression tests for mesh spacing unit conversion."""

    def test_micrometer_input_is_converted_to_millimeters(self) -> None:
        """A mesh value entered in micrometers must reach generation as millimeters."""
        self.assertEqual(0.05, normalized_mesh_spacing(50, "um"))

    def test_millimeter_spacing_displays_in_selected_unit(self) -> None:
        """Stored millimeter spacing must display in the selected unit."""
        self.assertEqual(50.0, mesh_spacing_from_mm(0.05, "um"))

    def test_legacy_point_density_still_migrates_in_mm_mode(self) -> None:
        """Old point-density values must not return through restored settings."""
        self.assertAlmostEqual(1.0 / 30.0, normalized_mesh_spacing(30, "mm"))


if __name__ == "__main__":
    unittest.main()

