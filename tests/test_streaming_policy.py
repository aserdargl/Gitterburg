from __future__ import annotations

import unittest

from services.streaming_policy import estimated_grid_points, requires_streaming


class StreamingPolicyTest(unittest.TestCase):
    """Automatic full-grid versus slab selection checks."""

    def test_user_wall_layers_case_requires_streaming(self) -> None:
        """A 10 mm cube at 0.01 mm must never enter the full-grid path."""
        values = {"length": 10.0, "width": 10.0, "height": 10.0, "mesh": 0.01}
        self.assertGreater(estimated_grid_points(values, 0.01), 1_000_000_000)
        self.assertTrue(requires_streaming(values, 0.01, 8_000_000))

    def test_small_grid_keeps_faster_full_pipeline(self) -> None:
        """Chunk overhead should be avoided for ordinary small models."""
        values = {"length": 8.0, "width": 8.0, "height": 8.0, "mesh": 0.1}
        self.assertFalse(requires_streaming(values, 0.1, 8_000_000))


if __name__ == "__main__":
    unittest.main()

