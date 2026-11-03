from __future__ import annotations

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
        """The binary-model dependencies use the shared boundary implementations."""
        from services.advanced_porous_generators import _binary_model_dependencies

        dependencies = _binary_model_dependencies()
        self.assertIs(dependencies.boundary_layer_mask, boundary_layer_mask)
        self.assertIs(dependencies.boundary_layer_pad_voxels, boundary_layer_pad_voxels)
        self.assertIs(dependencies.boundary_mask, boundary_mask)
        coordinates = _coordinates()
        np.testing.assert_array_equal(
            dependencies.boundary_mask(*coordinates, (2.0, 2.0, 2.0), "Spherical", 1.0),
            boundary_mask(*coordinates, (2.0, 2.0, 2.0), "Spherical", 1.0),
        )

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
