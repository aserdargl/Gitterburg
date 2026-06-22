from __future__ import annotations

import unittest

import numpy as np

from services.fdm_layer_quantizer import apply_fdm_layer_stair_steps, quantize_vertices_to_fdm_layers
from services.model_service_constants import (
    FDM_ENABLED_KEY,
    FDM_LAYER_THICKNESS_ENABLED_KEY,
    FDM_LAYER_THICKNESS_KEY,
)


class FdmLayerQuantizerTest(unittest.TestCase):
    """Regression checks for FDM/FFF layer-thickness geometry."""

    def test_disabled_fdm_keeps_vertices_unchanged(self) -> None:
        """Disabled FDM must preserve the old mesh path."""
        vertices = _vertices()
        result = quantize_vertices_to_fdm_layers(vertices, {})
        self.assertIs(result, vertices)

    def test_layer_thickness_snaps_z_coordinates(self) -> None:
        """Enabled layer thickness snaps generated vertices to layer steps."""
        result = quantize_vertices_to_fdm_layers(_vertices(), _fdm_values())
        np.testing.assert_allclose(result[:, 2], np.array([0.05, 0.25, 0.45], dtype=np.float32))

    def test_layer_stair_step_reports_metrics(self) -> None:
        """Enabled layer thickness reports analysis-useful layer metrics."""
        result = apply_fdm_layer_stair_steps(_vertices(), _fdm_values())

        self.assertEqual(3, result.metrics["layer_count"])
        self.assertEqual(0.2, result.metrics["layer_thickness"])
        self.assertGreater(result.metrics["max_z_shift"], 0.0)


def _vertices() -> np.ndarray:
    return np.array([[0.0, 0.0, 0.05], [1.0, 0.0, 0.27], [0.0, 1.0, 0.49]], dtype=np.float32)


def _fdm_values() -> dict[str, object]:
    return {
        FDM_ENABLED_KEY: True,
        FDM_LAYER_THICKNESS_ENABLED_KEY: True,
        FDM_LAYER_THICKNESS_KEY: 0.2,
    }


if __name__ == "__main__":
    unittest.main()
