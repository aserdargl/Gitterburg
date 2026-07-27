from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class UnboundedSampleDimensionsTest(unittest.TestCase):
    """Protect the desktop application's unbounded sample-size input path."""

    def test_shared_dimension_inputs_do_not_use_a_bounded_validator(self) -> None:
        """Length, width, and height must use the shared unbounded numeric validator."""
        source = (ROOT / "ui_components" / "mode_page_fields_mixin.py").read_text(encoding="utf-8")
        block = source.split("def _numeric_input_validator", 1)[1].split("def _signed_numeric_validator", 1)[0]
        self.assertIn("return self._signed_numeric_validator()", block)
        self.assertNotIn("QDoubleValidator(", block)


if __name__ == "__main__":
    unittest.main()

