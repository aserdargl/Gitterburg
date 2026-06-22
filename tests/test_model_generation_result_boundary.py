from __future__ import annotations

from pathlib import Path
import unittest

import services.model_service as model_service
from services.model_generation_result import generate_model_result


class ModelGenerationResultBoundaryTest(unittest.TestCase):
    """Regression tests for the model generation Result boundary."""

    def test_result_boundary_is_outside_model_service(self) -> None:
        """Model service must not own the Result wrapper function."""
        model_service_source = Path("services/model_service.py").read_text(encoding="utf-8")
        result_source = Path("services/model_generation_result.py").read_text(encoding="utf-8")
        self.assertNotIn("def generate_model_result", model_service_source)
        self.assertIn("def generate_model_result", result_source)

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
