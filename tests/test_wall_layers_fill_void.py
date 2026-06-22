from __future__ import annotations

import unittest

import numpy as np

from services.model_service_shape_fields import _wall_layer_meshes_from_signed_field


class WallLayersFillVoidTest(unittest.TestCase):
    """Regression tests for Wall Layers void fill behavior."""

    def test_legacy_core_material_values_do_not_fill_void(self) -> None:
        """Old core material settings must not recreate the removed core path."""
        _field, parts = _wall_layer_meshes_from_signed_field(
            *_sphere_field(),
            {
                "wall_layers_enabled": True,
                "wall_outer_thickness": 0.35,
                "wall_core_mode": "Material B",
                "wall_core_thickness": 99.0,
            },
        )

        self.assertIsNotNone(parts)
        self.assertIn("outer", parts)
        self.assertNotIn("core", parts or {})

    def test_fill_void_button_adds_core_part(self) -> None:
        """The new Fill Void button should add the inner material part."""
        _field, parts = _wall_layer_meshes_from_signed_field(
            *_sphere_field(),
            {
                "wall_layers_enabled": True,
                "wall_outer_thickness": 0.35,
                "wall_inner_thickness": 0.35,
                "wall_fill_void_material": True,
            },
        )

        self.assertIsNotNone(parts)
        self.assertIn("outer", parts)
        self.assertIn("core", parts or {})

    def test_fill_void_without_inner_thickness_keeps_void_empty(self) -> None:
        """Fill Void needs the new Inner value instead of old core fallbacks."""
        _field, parts = _wall_layer_meshes_from_signed_field(
            *_sphere_field(),
            {
                "wall_layers_enabled": True,
                "wall_outer_thickness": 0.35,
                "wall_fill_void_material": True,
                "wall_core_thickness": 99.0,
            },
        )

        self.assertIsNotNone(parts)
        self.assertNotIn("core", parts or {})


def _sphere_field() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    coords = np.linspace(-1.2, 1.2, 15, dtype=np.float32)
    real_x, real_y, real_z = np.meshgrid(coords, coords, coords, indexing="ij")
    signed = real_x**2 + real_y**2 + real_z**2 - 1.0
    return signed.astype(np.float32), real_x, real_y, real_z


if __name__ == "__main__":
    unittest.main()
