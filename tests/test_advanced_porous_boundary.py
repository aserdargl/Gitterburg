from __future__ import annotations

from pathlib import Path
import unittest

import numpy as np

from services.advanced_porous_boundary import (
    boundary_layer_mask,
    boundary_layer_pad_voxels,
    boundary_mask,
    normalized_boundary_layer_sides,
)


class AdvancedPorousBoundaryTests(unittest.TestCase):
    """Regression tests for extracted advanced porous boundary helpers."""

    def test_generator_delegates_boundary_helpers_to_service(self) -> None:
        """Generator module must not reintroduce boundary helper internals."""
        source = Path("services/advanced_porous_generators.py").read_text(encoding="utf-8")

        self.assertIn("from services.advanced_porous_boundary import", source)
        self.assertNotIn("def _boundary_layer_mask", source)
        self.assertNotIn("def _boundary_layer_pad_voxels", source)
        self.assertNotIn("def _normalized_boundary_layer_sides", source)
        self.assertNotIn("def _sandwich_mask", source)

    def test_default_cuboid_boundary_layer_pads_z_sides(self) -> None:
        """Default cuboid boundary layers must keep the old z-side behavior."""
        values = {"boundary_layers_enabled": True, "boundary_layer_thickness": 1.0}

        pads = boundary_layer_pad_voxels(values, (10.0, 10.0, 10.0), (11, 11, 11))

        self.assertEqual((0, 0, 0, 0, 1, 1), pads)
        sides = normalized_boundary_layer_sides({"boundary_layer_sides": {}}, "Cuboid")
        self.assertTrue(sides["zmin"])
        self.assertTrue(sides["zmax"])

    def test_boundary_masks_keep_shape_semantics(self) -> None:
        """Boundary mask helpers must preserve cuboid and spherical behavior."""
        real_x, real_y, real_z = _coordinates()

        cuboid = boundary_mask(real_x, real_y, real_z, (2.0, 2.0, 2.0), "Cuboid", 1.0)
        spherical = boundary_mask(real_x, real_y, real_z, (2.0, 2.0, 2.0), "Spherical", 1.0)

        self.assertTrue(bool(np.all(cuboid)))
        self.assertTrue(bool(spherical[1, 1, 1]))
        self.assertFalse(bool(spherical[0, 0, 0]))

    def test_boundary_layer_mask_builds_outward_z_shell(self) -> None:
        """Boundary layer mask must build an outward shell for selected sides."""
        real_x, real_y, real_z = _coordinates(-1.0, 3.0)
        values = {
            "boundary_layers_enabled": True,
            "boundary_layer_direction": "Outward",
            "boundary_layer_thickness": 1.0,
            "boundary_layer_sides": {"zmin": True, "zmax": True},
        }

        mask = boundary_layer_mask(real_x, real_y, real_z, (2.0, 2.0, 2.0), values)

        self.assertTrue(bool(mask[1, 1, 0]))
        self.assertTrue(bool(mask[1, 1, -1]))
        self.assertFalse(bool(mask[1, 1, 1]))


def _coordinates(start: float = 0.0, stop: float = 2.0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    axis = np.linspace(start, stop, 3, dtype=np.float32)
    return np.meshgrid(axis, axis, axis, indexing="ij")


if __name__ == "__main__":
    unittest.main()
