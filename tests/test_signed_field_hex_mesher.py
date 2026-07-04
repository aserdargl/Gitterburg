from __future__ import annotations

import unittest

import numpy as np

from services.signed_field_hex_mesher import hexahedralize_signed_field
from services.signed_field_volume_mesher import SignedFieldVolumeInput
from services.solid_volume_constants import VTK_HEXAHEDRON_CELL_TYPE


class SignedFieldHexMesherTest(unittest.TestCase):
    """Regression tests for fast signed-field hexahedral meshing."""

    def test_torus_hole_is_preserved_by_hex_mesh(self) -> None:
        """Voxel hex meshing must not fill the central pore."""
        result = hexahedralize_signed_field(_torus_input())

        self.assertTrue(result.is_success, result.error)
        self.assertEqual(-1, result.value.find_containing_cell((0.0, 0.0, 0.0)))
        self.assertTrue(np.all(result.value.celltypes == VTK_HEXAHEDRON_CELL_TYPE))

    def test_hex_volume_tracks_signed_field_geometry_roughly(self) -> None:
        """Voxel hex volume must stay in the expected rough approximation band."""
        result = hexahedralize_signed_field(_torus_input())
        expected_volume = 2.0 * np.pi * np.pi * 0.9 * 0.25**2

        self.assertTrue(result.is_success, result.error)
        self.assertLess(abs(result.value.volume - expected_volume) / expected_volume, 0.35)


def _torus_input() -> SignedFieldVolumeInput:
    axis = np.linspace(-1.4, 1.4, 28, dtype=np.float32)
    x, y, z = np.meshgrid(axis, axis, axis, indexing="ij")
    field = (np.sqrt(x * x + y * y) - 0.9) ** 2 + z * z - 0.25**2
    bounds = (float(axis[0]), float(axis[0]), float(axis[0]))
    upper = (float(axis[-1]), float(axis[-1]), float(axis[-1]))
    return SignedFieldVolumeInput(field.astype(np.float32), bounds, upper)


if __name__ == "__main__":
    unittest.main()

