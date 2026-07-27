from __future__ import annotations

from types import SimpleNamespace
import unittest

import numpy as np

from browser.api.preview_scalar_values import scalar_values_for_vertices


class PreviewScalarValuesTest(unittest.TestCase):
    """Protect browser scalar overlays from visual-only placeholder data."""

    def test_samples_real_model_field_at_mesh_vertices(self) -> None:
        """Trilinear samples must come from the generated model field."""
        field = np.arange(8, dtype=np.float32).reshape(2, 2, 2)
        model = SimpleNamespace(
            vertices=np.asarray([[0, 0, 0], [1, 1, 1]], dtype=np.float32),
            visualization_field=field,
            grid_min=(0, 0, 0),
            grid_max=(1, 1, 1),
        )

        values = scalar_values_for_vertices(model, "visualization_field")

        self.assertEqual([0.0, 7.0], values.tolist())

    def test_uniform_density_is_the_gradient_fallback(self) -> None:
        """The old empty Gradient path must not return when density is uniform."""
        model = SimpleNamespace(
            vertices=np.zeros((3, 3), dtype=np.float32),
            visualization_field=None,
            stats=SimpleNamespace(relative_density=0.42),
        )

        values = scalar_values_for_vertices(model, "visualization_field")

        self.assertEqual([42.0, 42.0, 42.0], values.tolist())


if __name__ == "__main__":
    unittest.main()
