import unittest
from typing import Any, cast

from main_ui import GitterburgApp


class _TextChoice:
    def __init__(self, value: str):
        self.value = value

    def currentText(self) -> str:
        return self.value


class _NumericText:
    def __init__(self, value: str):
        self.value = value

    def text(self):
        return self.value


class _InvalidText:
    def text(self):
        return "solid"


class _BadControl:
    pass


class HybridMergeParameterValueTests(unittest.TestCase):
    def test_choice_control_uses_current_text(self):
        value = GitterburgApp._collect_merge_parameter_value(cast(Any, None), _TextChoice("Blend"))
        self.assertEqual(value, "Blend")

    def test_numeric_text_control_converts_to_float(self):
        value = GitterburgApp._collect_merge_parameter_value(cast(Any, None), _NumericText("12.75"))
        self.assertEqual(value, 12.75)

    def test_text_control_keeps_non_numeric(self):
        value = GitterburgApp._collect_merge_parameter_value(cast(Any, None), _InvalidText())
        self.assertEqual(value, "solid")

    def test_missing_text_control_drops_to_none(self):
        value = GitterburgApp._collect_merge_parameter_value(cast(Any, None), _BadControl())
        self.assertIsNone(value)


if __name__ == "__main__":
    unittest.main()
