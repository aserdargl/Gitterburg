from __future__ import annotations

import unittest

from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from services.model_service_constants import FIELD_THICKNESS_KEY
from ui_components.density_thickness_memory import (
    density_thickness_memory_text,
    initialize_density_thickness_memory,
    remember_density_thickness_text,
)
from ui_components.mode_page_core_mixin import ModePageCoreMixin
from ui_components.mode_value_collectors import STRUCTURE_DENSITY_PROPERTY


class DensityThicknessMemoryTests(unittest.TestCase):
    """Regression checks for density/thickness UI value memory."""

    def test_first_thickness_switch_keeps_thickness_default(self) -> None:
        """A first switch from 30 percent density must show thickness, not 30 mm."""
        control = _PropertyControl()
        initialize_density_thickness_memory(control, 30.0, 1.0)
        remember_density_thickness_text(control, True, "30")
        self.assertEqual("1.0", density_thickness_memory_text(control, False))

    def test_user_values_are_remembered_per_mode(self) -> None:
        """User edits in density and thickness modes must not overwrite each other."""
        control = _PropertyControl()
        initialize_density_thickness_memory(control, 30.0, 1.0)
        remember_density_thickness_text(control, False, "0.65")
        remember_density_thickness_text(control, True, "42")
        self.assertEqual("42", control.property(STRUCTURE_DENSITY_PROPERTY))
        self.assertEqual("0.65", control.property(FIELD_THICKNESS_KEY))

    def test_old_inline_persisted_path_is_not_restored(self) -> None:
        host = _ModePageHost()
        page = QWidget()
        host._add_density_mode_input(QVBoxLayout(page), "Normal", "Normal_dens", "Relative Density", 30.0)
        density = host.app.inputs["Normal_dens"]
        self.assertEqual("30.0", density.property(STRUCTURE_DENSITY_PROPERTY))
        self.assertEqual("1.0", density.property(FIELD_THICKNESS_KEY))
        remember_density_thickness_text(density, True, "42")
        remember_density_thickness_text(density, False, "0.65")
        self.assertEqual("42", density_thickness_memory_text(density, True))
        self.assertEqual("0.65", density_thickness_memory_text(density, False))

    def test_mode_page_builds_separate_density_and_thickness_inputs(self) -> None:
        """The standard mode row must expose both values without a toggle."""
        QApplication.instance() or QApplication([])
        host = _ModePageHost()
        page = QWidget()
        layout = QVBoxLayout(page)

        host._add_density_mode_input(layout, "Region Studio", "Region Studio_dens", "Relative Density", 30.0)
        field = host.app.inputs["Region Studio_dens"]
        thickness = host.app.inputs["Region Studio_field_thickness"]

        self.assertEqual("30.0", field.text())
        self.assertEqual("1.0", thickness.text())
        self.assertEqual("1.0", field.property(FIELD_THICKNESS_KEY))
        self.assertNotIn("Region Studio_thickness_control_mode", host.app.inputs)


class _PropertyControl:
    def __init__(self) -> None:
        self._properties = {}

    def setProperty(self, key: str, value: object) -> None:
        self._properties[key] = value

    def property(self, key: str) -> object:
        return self._properties.get(key)


class _ModePageApp:
    input_button_font_size = 12
    action_button_font_size = 12
    input_text_font_size = 12
    merge_button_font_size = 11

    def __init__(self) -> None:
        self.inputs = {}
        self.input_meta = {}

    def _global_line_edit_style(self) -> str:
        return ""

    def _global_dropdown_style(self) -> str:
        return ""


class _ModePageHost(ModePageCoreMixin):
    def __init__(self) -> None:
        self.app = _ModePageApp()


if __name__ == "__main__":
    unittest.main()
