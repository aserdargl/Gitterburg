from __future__ import annotations

import unittest

from services.model_generation_context import build_model_generation_context


class ModelGenerationContextTest(unittest.TestCase):
    """Regression tests for extracted model generation context building."""

    def test_context_preserves_grid_lengths_and_offsets(self) -> None:
        """Boundary layers and sandwich thickness must resolve as before."""
        values = {
            "length": 10.0,
            "width": 20.0,
            "height": 30.0,
            "boundary": "Cuboid",
            "radius": 4.0,
            "sandwich_enabled": True,
            "sandwich_thickness": 2.5,
        }
        context = build_model_generation_context(values, lambda _values, _boundary: (1.0, 2.0, 3.0, 4.0, 5.0, 6.0))

        self.assertEqual([13.0, 27.0, 46.0], context.grid_lengths)
        self.assertEqual((1.0, 3.0, 7.5), context.object_offset)
        self.assertEqual(4.0, context.radius_value)

    def test_model_service_uses_context_builder(self) -> None:
        from source_pipeline_fixtures import model_stage_call

        model, call = model_stage_call("build_model_generation_context")
        self.assertEqual("Cuboid", call.args[0]["boundary"])
        self.assertTrue(callable(call.args[1]))


if __name__ == "__main__":
    unittest.main()
