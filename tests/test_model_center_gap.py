from __future__ import annotations

import unittest

import numpy as np

from services.model_center_gap import center_gap_threshold
from services.model_service import generate_model


class ModelCenterGapTest(unittest.TestCase):
    """Physical checks for the centered TPMS channel."""

    def setUp(self) -> None:
        axis = np.linspace(-2.0, 2.0, 41, dtype=np.float32)
        self.x, self.y, self.z = np.meshgrid(axis, axis, axis, indexing="ij")
        self.field = self.x.copy()
        self.mask = np.ones_like(self.field, dtype=bool)

    def test_gap_width_maps_to_centered_half_threshold(self) -> None:
        """A 0.4 mm full gap removes 0.2 mm on each side of F=0."""
        threshold = center_gap_threshold(
            {"center_gap_enabled": True, "center_gap_mm": 0.4},
            self.field, self.mask, self.x, self.y, self.z, 0.5,
        )
        self.assertAlmostEqual(0.2, float(threshold), places=4)

    def test_gap_cannot_consume_entire_wall(self) -> None:
        """The channel must remain smaller than the generated TPMS thickness."""
        with self.assertRaisesRegex(ValueError, "must be smaller"):
            center_gap_threshold(
                {"center_gap_enabled": True, "center_gap_mm": 1.1},
                self.field, self.mask, self.x, self.y, self.z, 0.5,
            )

    def test_wall_layers_generation_builds_a_center_gapped_tpms(self) -> None:
        """The Wall Layers mode must generate through the new centered-gap path."""
        values = _generation_values()
        # Physical wall thickness is reported for full generations only; previews skip it.
        model = generate_model("Wall Layers", values, is_preview=False)
        self.assertGreater(len(model.faces), 0)
        self.assertGreater(float(model.profile["physical_thickness_mm"]), values["center_gap_mm"])
        self.assertGreater(float(values["center_gap_threshold"]), 0.0)


def _generation_values() -> dict[str, object]:
    return {
        "length": 4.0, "width": 4.0, "height": 4.0, "mesh": 0.4,
        "boundary": "Cuboid", "radius": 0.0, "cell": 2.0, "density": 30.0,
        "tpms": "Gyroid", "lattice_family": "tpms", "center_gap_enabled": True,
        "center_gap_mm": 0.1, "wall_layers_enabled": False, "sandwich_enabled": False,
        "boundary_layers_enabled": False, "custom_enabled": False,
        "thickness_control_mode": "density",
    }


if __name__ == "__main__":
    unittest.main()
