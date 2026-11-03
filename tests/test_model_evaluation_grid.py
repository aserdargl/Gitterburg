from __future__ import annotations

import unittest

import numpy as np

from services.model_evaluation_grid import build_evaluation_grid
from services.model_generation_context import ModelGenerationContext
from services.model_grid_builder import ModelGrid


class ModelEvaluationGridTest(unittest.TestCase):
    """Regression tests for extracted evaluation coordinate building."""

    def test_object_coordinates_apply_context_offset(self) -> None:
        """Object-space coordinates must preserve the old offset behavior."""
        grid = build_evaluation_grid({}, _context(), _model_grid(), _identity_twist)
        np.testing.assert_allclose(grid.object_real_x, np.array([0.0, 1.0]))
        np.testing.assert_allclose(grid.object_real_y, np.array([-1.0, 0.0]))
        np.testing.assert_allclose(grid.object_real_z, np.array([-2.0, -1.0]))

    def test_twist_uses_injected_applier(self) -> None:
        """Twist handling must stay injectable rather than hard-coded."""
        grid = build_evaluation_grid({"twist_enabled": True}, _context(), _model_grid(), _constant_twist)
        np.testing.assert_allclose(grid.eval_x_grid, np.array([10.0, 10.0]))
        np.testing.assert_allclose(grid.eval_real_z, np.array([60.0, 60.0]))

    def test_model_service_delegates_evaluation_grid(self) -> None:
        from source_pipeline_fixtures import model_stage_call

        model, call = model_stage_call("build_evaluation_grid")
        self.assertEqual(4.0, call.args[0]["length"])
        self.assertEqual((4.0, 4.0, 4.0), tuple(call.args[1].lengths))


def _context() -> ModelGenerationContext:
    return ModelGenerationContext(
        lengths=[10.0, 10.0, 10.0],
        sandwich_enabled=False,
        sandwich_thickness=0.0,
        boundary_type="Cuboid",
        radius_value=0.0,
        boundary_layer_pad=(1.0, 0.0, 2.0, 0.0, 3.0, 0.0),
        grid_lengths=[10.0, 10.0, 10.0],
        object_offset=(1.0, 2.0, 3.0),
    )


def _model_grid() -> ModelGrid:
    values = np.array([1.0, 2.0])
    mask = np.array([True, True])
    return ModelGrid(values, values, values, values, values, values, mask, values, np.array([2]), 1.0, [1.0])


def _identity_twist(*args):
    return args[:6]


def _constant_twist(*_args):
    return tuple(np.array([value, value]) for value in [10.0, 20.0, 30.0, 40.0, 50.0, 60.0])


if __name__ == "__main__":
    unittest.main()

