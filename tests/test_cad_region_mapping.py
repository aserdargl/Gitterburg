from __future__ import annotations

import unittest

import numpy as np

from services.cad_region_mapping import preserved_geometry_shell_field


class CadRegionMappingTests(unittest.TestCase):
    """Regression tests for CAD wall preservation mapping."""

    def test_preserved_geometry_shell_field_keeps_boundary_wall(self) -> None:
        """Preserved wall field must be solid only near the imported boundary."""
        boundary = np.asarray([-0.1, -0.8, 0.2], dtype=np.float32)

        field = preserved_geometry_shell_field({"cad_preserve_shell_thickness": 0.25}, boundary)

        self.assertIsNotNone(field)
        self.assertLessEqual(float(field[0]), 0.0)
        self.assertGreater(float(field[1]), 0.0)
        self.assertGreater(float(field[2]), 0.0)


if __name__ == "__main__":
    unittest.main()
