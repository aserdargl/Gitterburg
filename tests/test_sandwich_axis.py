from __future__ import annotations

import unittest

import numpy as np

from services.advanced_porous_model_builder import _sandwich_binary
from services.model_generation_context import build_model_generation_context
from services.model_service_shape_fields import _outward_sandwich_signed_field


class SandwichAxisTests(unittest.TestCase):
    """Regression tests for axis-aware sandwich panel generation."""

    def test_context_expands_only_selected_axis(self) -> None:
        """X selection must expand and offset X without restoring the old Z path."""
        context = build_model_generation_context(_values("x"), lambda *_: (0.0,) * 6)

        self.assertEqual([12.0, 20.0, 30.0], context.grid_lengths)
        self.assertEqual((1.0, 0.0, 0.0), context.object_offset)
        self.assertEqual("x", context.sandwich_axis)

    def test_outward_field_places_panels_normal_to_y(self) -> None:
        """Y selection must create panels at both expanded Y ends."""
        coordinate = np.array([0.5, 2.0, 21.5, 10.0], dtype=np.float32)
        x_coordinate = np.full_like(coordinate, 5.0)
        z_coordinate = np.full_like(coordinate, 15.0)
        field = _outward_sandwich_signed_field(x_coordinate, coordinate, z_coordinate, [10.0, 20.0, 30.0], "Cuboid", 0.0, 1.0, "y")

        self.assertLess(field[0], 0.0)
        self.assertGreater(field[1], 0.0)
        self.assertLess(field[2], 0.0)
        self.assertGreater(field[3], 0.0)

    def test_binary_builder_pads_selected_axis(self) -> None:
        """Binary porous generation must not fall back to Z padding."""
        binary = np.zeros((3, 3, 3), dtype=bool)
        padded, lengths, offset = _sandwich_binary(binary, _values("x"), (10.0, 20.0, 30.0))

        self.assertEqual((5, 3, 3), padded.shape)
        self.assertEqual((12.0, 20.0, 30.0), lengths)
        self.assertEqual((1.0, 0.0, 0.0), offset)
        self.assertTrue(np.all(padded[[0, -1], :, :]))


def _values(axis: str) -> dict[str, object]:
    return {
        "length": 10.0,
        "width": 20.0,
        "height": 30.0,
        "boundary": "Cuboid",
        "sandwich_enabled": True,
        "sandwich_thickness": 1.0,
        "sandwich_axis": axis,
    }


if __name__ == "__main__":
    unittest.main()
