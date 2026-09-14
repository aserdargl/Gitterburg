"""Behavior checks for the Manifold3D-to-voxel Boolean chain."""

import unittest
from unittest.mock import patch

import numpy as np
import trimesh

from core.porous import _build_boolean_result_mesh


class PorousBooleanBackendTest(unittest.TestCase):
    """Keep the exact mesh engine primary and voxel conversion recoverable."""

    def test_manifold_path_does_not_restore_voxel_as_primary(self) -> None:
        """A valid mesh Boolean must complete without invoking voxel fallback."""
        inputs = _boolean_inputs()
        with patch("core.porous._build_boolean_porous_voxel_fallback", side_effect=AssertionError("voxel path")):
            result = _build_boolean_result_mesh(*inputs)
        self.assertLess(result.volume, inputs[0].volume)

    def test_failed_mesh_union_uses_existing_voxel_fallback(self) -> None:
        """A backend failure must retain the recoverable voxel path."""
        inputs, fallback = _boolean_inputs(), trimesh.creation.box((1.0, 1.0, 1.0))
        with patch("core.porous.trimesh.boolean.union", return_value=None):
            with patch("core.porous._build_boolean_porous_voxel_fallback", return_value=fallback):
                result = _build_boolean_result_mesh(*inputs)
        self.assertIs(fallback, result)


def _boolean_inputs() -> tuple:
    extents = np.array([4.0, 4.0, 4.0])
    centers = np.array([[0.0, 0.0, 0.0]])
    radii = np.array([1.0])
    base = trimesh.creation.box(extents)
    pores = [trimesh.creation.icosphere(subdivisions=2, radius=1.0)]
    return base, pores, extents, centers, radii


if __name__ == "__main__":
    unittest.main()

