import unittest

import numpy as np

from services.negative_geometry_field import complement_signed_field
from services.model_service import generate_model


class NegativeGeometryTests(unittest.TestCase):
    """Regression coverage for the shared negative geometry operation."""

    def test_swaps_solid_and_void_inside_boundary(self) -> None:
        """Negative generation must invert signs inside the model boundary."""
        signed = np.array([-2.0, 3.0], dtype=np.float32)
        boundary = np.array([-1.0, -1.0], dtype=np.float32)

        result = complement_signed_field(signed, boundary)

        np.testing.assert_array_equal(result, np.array([2.0, -1.0], dtype=np.float32))

    def test_does_not_make_outside_boundary_solid(self) -> None:
        """Complement generation must keep points outside the boundary void."""
        signed = np.array([4.0], dtype=np.float32)
        boundary = np.array([2.0], dtype=np.float32)

        result = complement_signed_field(signed, boundary)

        np.testing.assert_array_equal(result, boundary)

    def test_generation_reports_complementary_density(self) -> None:
        """Negative generation must not restore the ordinary solid phase."""
        values = _generation_values()
        ordinary = generate_model("Normal", dict(values))
        negative = generate_model("Normal", {**values, "negative_geometry": True})

        self.assertAlmostEqual(
            ordinary.stats.relative_density + negative.stats.relative_density,
            1.0,
            delta=0.02,
        )


def _generation_values() -> dict[str, float | str]:
    """Return a small deterministic TPMS generation input."""
    return {
        "length": 4.0, "width": 4.0, "height": 4.0, "mesh": 0.5,
        "boundary": "Cuboid", "radius": 0.0, "cell": 2.0,
        "density": 30.0, "tpms": "Gyroid", "lattice_family": "tpms",
    }


if __name__ == "__main__":
    unittest.main()
