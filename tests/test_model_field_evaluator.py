from __future__ import annotations

from pathlib import Path
import unittest

import numpy as np

from services.model_field_evaluator import FieldEvaluationInput, evaluate_model_field


class ModelFieldEvaluatorTest(unittest.TestCase):
    """Regression tests for extracted scalar field evaluation."""

    def test_custom_field_evaluates_equation(self) -> None:
        """Custom field mode must keep equation evaluation behavior."""
        input_data = _input("Custom Field", {"custom_equation": "x + y + z"})
        result = evaluate_model_field(input_data)
        np.testing.assert_allclose(result.field_values, np.array([6.0, 6.0]))

    def test_voronoi_field_sets_visualization_metadata(self) -> None:
        """Voronoi mode must keep its field visualization metadata."""
        input_data = _input("Voronoi Cell", {"seed_count": 2, "random_seed": 1})
        result = evaluate_model_field(input_data)
        self.assertEqual("Voronoi Metric", result.visualization_label)
        self.assertIs(result.visualization_field, result.field_values)

    def test_model_service_delegates_field_evaluation(self) -> None:
        """Model service must not reintroduce inline scalar field branches."""
        source = Path("services/model_service.py").read_text(encoding="utf-8")
        self.assertIn("evaluate_model_field(", source)
        self.assertNotIn('if mode == "Custom Field":', source)
        self.assertNotIn("_build_sequential_merge", source)


def _input(mode: str, values: dict) -> FieldEvaluationInput:
    array = np.array([1.0, 1.0])
    merged_values = {"tpms": "Gyroid", **values}
    return FieldEvaluationInput(
        mode=mode,
        values=merged_values,
        lattice_family="tpms",
        lattice_eval=lambda _name, x, _y, _z: x,
        eval_x_grid=array,
        eval_y_grid=array * 2,
        eval_z_grid=array * 3,
        eval_real_x=array,
        eval_real_y=array,
        eval_real_z=array,
        real_x=array,
        real_y=array,
        real_z=array,
        lengths=[1.0, 1.0, 1.0],
        mask=np.array([True, True]),
    )


if __name__ == "__main__":
    unittest.main()

