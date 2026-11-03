from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class UnboundedSampleDimensionsTest(unittest.TestCase):
    """Protect the desktop application's unbounded sample-size input path."""

    def test_shared_dimension_inputs_do_not_use_a_bounded_validator(self) -> None:
        from PySide6.QtGui import QValidator
        from ui_components.mode_page_fields_mixin import ModePageFieldsMixin
        host = ModePageFieldsMixin()
        for key in ("Normal_lx", "Normal_ly", "Normal_lz"):
            validator = host._numeric_input_validator(key, "mm")
            for value in ("1000000000", "-1000000000", "1.23456789"):
                self.assertEqual(QValidator.State.Acceptable, validator.validate(value, 0)[0], (key, value))


if __name__ == "__main__":
    unittest.main()

