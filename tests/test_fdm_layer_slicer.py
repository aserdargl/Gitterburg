from __future__ import annotations

import unittest

import numpy as np

from services.fdm_layer_slicer import slice_model_layers


class FdmLayerSlicerTest(unittest.TestCase):
    """Regression checks for non-destructive FDM layer slicing."""

    def test_slice_model_layers_reports_layer_metrics_without_mutation(self) -> None:
        """Layer slicing must compute Z slices without changing vertices."""
        vertices = np.asarray([[0.0, 0.0, 0.05], [0.0, 0.0, 0.21], [0.0, 0.0, 0.49]], dtype=np.float32)
        original = vertices.copy()

        metrics = slice_model_layers(vertices, 0.2)

        np.testing.assert_allclose(original, vertices)
        self.assertTrue(metrics["enabled"])
        self.assertEqual(3, metrics["layer_count"])
        self.assertEqual([0.05000000074505806, 0.25000000074505807, 0.4500000007450581], metrics["slice_z"])


if __name__ == "__main__":
    unittest.main()

