from __future__ import annotations

import unittest

import services.model_service as model_service
from services.model_generation_result import generate_model_result


class ModelGenerationResultBoundaryTest(unittest.TestCase):
    """Regression tests for the model generation Result boundary."""

    def test_result_boundary_is_outside_model_service(self) -> None:
        self.assertNotIn("generate_model_result", vars(model_service))
        self.assertEqual("services.model_generation_result", generate_model_result.__module__)

    def test_generation_errors_are_returned_as_result(self) -> None:
        """Generation errors must still be returned through Result.fail."""
        result = generate_model_result("Normal", {}, None, None, None, False)
        self.assertFalse(result.is_success)
        error = result.error
        self.assertIsInstance(error, str)
        self.assertIn("Model generation failed", str(error))

    def test_model_service_imports_cancel_helper(self) -> None:
        """Model service must keep cancellation helper available after splitting files."""
        with self.assertRaises(model_service.GenerationCancelledError):
            model_service._raise_if_cancelled(lambda: True)


if __name__ == "__main__":
    unittest.main()
