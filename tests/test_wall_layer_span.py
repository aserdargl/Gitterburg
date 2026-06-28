from __future__ import annotations

import unittest

from services.wall_layer_span import wall_layer_span


class WallLayerSpanTest(unittest.TestCase):
    """Regression checks for the displayed and generated wall-layer span."""

    def test_span_includes_only_inter_layer_gaps(self) -> None:
        """Three walls have three material bands and two gaps."""
        self.assertAlmostEqual(2.5, wall_layer_span(0.5, 0.5, 3))

    def test_single_wall_has_no_gap(self) -> None:
        """A gap cannot exist without an adjacent wall layer."""
        self.assertAlmostEqual(0.4, wall_layer_span(0.4, 9.0, 1))

    def test_zero_layers_has_zero_span(self) -> None:
        """The removed wall-toggle path must not be replaced by negative span."""
        self.assertEqual(0.0, wall_layer_span(0.5, 0.5, 0))


if __name__ == "__main__":
    unittest.main()

