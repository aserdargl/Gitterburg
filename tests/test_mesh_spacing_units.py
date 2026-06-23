from __future__ import annotations

import unittest

from constants import MESH_AUTO_TARGET_POINTS, MESH_SPACING_MIN_MM
from services.mesh_auto_spacing import auto_mesh_spacing
from services.mesh_spacing import mesh_spacing_from_mm, mesh_spacing_unit_range, normalized_mesh_spacing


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

    def test_spacing_minimum_is_one_micron_in_millimeters(self) -> None:
        """Mesh spacing must allow 0.001 mm and clamp lower restored values."""
        self.assertEqual(MESH_SPACING_MIN_MM, normalized_mesh_spacing(0.0005, "mm"))
        self.assertEqual(MESH_SPACING_MIN_MM, mesh_spacing_unit_range("mm")[0])

    def test_centimeter_unit_range_keeps_one_micron_resolution(self) -> None:
        """Converted display units must not fall back to the old 0.01 limit."""
        self.assertAlmostEqual(0.0001, mesh_spacing_unit_range("cm")[0])

    def test_auto_spacing_scales_with_part_volume(self) -> None:
        """Auto mesh must choose coarser spacing for larger generated parts."""
        small = auto_mesh_spacing(1.0, 1.0, 1.0)
        large = auto_mesh_spacing(10.0, 10.0, 10.0)

        self.assertEqual(100_000, MESH_AUTO_TARGET_POINTS)
        self.assertAlmostEqual((1.0 / MESH_AUTO_TARGET_POINTS) ** (1.0 / 3.0), small)
        self.assertGreater(large, small)

    def test_manual_spacing_still_allows_one_micron_after_auto_change(self) -> None:
        """Coarser Auto Mesh must not raise the manual mesh floor."""
        self.assertEqual(0.001, normalized_mesh_spacing(0.001, "mm"))


if __name__ == "__main__":
    unittest.main()
