from __future__ import annotations

import unittest

import numpy as np

from services.model_service_shape_fields import _wall_layer_meshes_from_signed_field


class WallLayersMultiLayerTest(unittest.TestCase):
    """Regression tests for surface-depth concentric shells with gaps."""

    def test_single_layer_creates_outer_shell(self) -> None:
        """One layer yields a single concentric solid shell part."""
        signed, boundary, rx, ry, rz = _ball_fields()
        _field, parts = _wall_layer_meshes_from_signed_field(
            signed, boundary, rx, ry, rz,
            {
                "wall_layers_enabled": True,
                "wall_layer_thickness": 0.25,
                "wall_layer_gap": 0.25,
                "wall_layer_count": 1,
            },
        )

        self.assertIsNotNone(parts)
        self.assertIn("layer_0", parts or {})
        self.assertNotIn("layer_1", parts or {})

    def test_multiple_layers_create_concentric_parts_with_gap(self) -> None:
        """A count above one produces separate shells with empty gaps."""
        signed, boundary, rx, ry, rz = _ball_fields()
        new_field, parts = _wall_layer_meshes_from_signed_field(
            signed, boundary, rx, ry, rz,
            {
                "wall_layers_enabled": True,
                "wall_layer_thickness": 0.2,
                "wall_layer_gap": 0.2,
                "wall_layer_count": 2,
            },
        )

        self.assertIsNotNone(parts)
        self.assertIn("layer_0", parts or {})
        self.assertGreaterEqual(len(parts or {}), 2)
        # The gap band must stay empty: some voxels inside the domain become void.
        domain = boundary <= 0.0
        self.assertTrue(np.any((new_field > 0.0) & domain))

    def test_zero_count_disables_walls(self) -> None:
        signed, boundary, rx, ry, rz = _ball_fields()
        field, parts = _wall_layer_meshes_from_signed_field(
            signed, boundary, rx, ry, rz,
            {"wall_layers_enabled": True, "wall_layer_thickness": 0.3, "wall_layer_count": 0},
        )

        self.assertIsNone(parts)
        np.testing.assert_array_equal(field, signed)

    def test_zero_thickness_disables_walls(self) -> None:
        signed, boundary, rx, ry, rz = _ball_fields()
        field, parts = _wall_layer_meshes_from_signed_field(
            signed, boundary, rx, ry, rz,
            {"wall_layers_enabled": True, "wall_layer_thickness": 0.0, "wall_layer_count": 3},
        )

        self.assertIsNone(parts)
        np.testing.assert_array_equal(field, signed)


def _ball_fields() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    coords = np.linspace(-1.2, 1.2, 21, dtype=np.float32)
    real_x, real_y, real_z = np.meshgrid(coords, coords, coords, indexing="ij")
    boundary = (real_x**2 + real_y**2 + real_z**2 - 1.0).astype(np.float32)
    signed = boundary.copy()  # solid lattice fills the whole ball interior
    return signed, boundary, real_x, real_y, real_z


if __name__ == "__main__":
    unittest.main()
