from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import tempfile
import unittest

import numpy as np

from services.custom_equation_catalog import save_custom_equation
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

    def test_saved_custom_equation_does_not_fallback_to_builtin_field(self) -> None:
        """Selecting a saved custom name must evaluate the stored equation."""
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "catalog.json"
            save_custom_equation("Saved Field", "tpms", "X + Z", "", state_file)
            input_data = _input("Normal", {"tpms": "Saved Field"})
            with patch("services.custom_equation_catalog._state_file_path", return_value=state_file):
                result = evaluate_model_field(input_data)
            np.testing.assert_allclose(result.field_values, np.array([4.0, 4.0]))

    def test_lattice_metric_transforms_lattice_phase_coordinates(self) -> None:
        """Tetragonal metrics must reach the lattice evaluator."""
        input_data = _input("Normal", {"unit_cell_system": "Tetragonal", "unit_cell_c_over_a": 2.0})
        input_data = FieldEvaluationInput(**{**input_data.__dict__, "lattice_family": "lattice"})
        result = evaluate_model_field(input_data)
        np.testing.assert_allclose(result.field_values, np.array([1.0, 1.0]))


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

