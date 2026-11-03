import unittest

from constants import C_BTN_BLUE, C_BTN_GREEN, C_BTN_RED
from ui_components.button_styles import density_thickness_mode_button_style


class DensityThicknessButtonStyleTest(unittest.TestCase):
    """Regression checks for density/thickness mode colors."""

    def test_density_is_blue_and_thickness_is_green(self) -> None:
        """Density mode must stay blue while thickness mode renders green."""
        density_style = density_thickness_mode_button_style(True)
        thickness_style = density_thickness_mode_button_style(False)

        self.assertIn(f"background: {C_BTN_BLUE}", density_style)
        self.assertIn(f"background: {C_BTN_GREEN}", thickness_style)
        self.assertNotIn(C_BTN_RED, thickness_style)

    def test_standard_mode_rows_use_two_inputs_without_mode_button(self) -> None:
        from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget
        from test_density_thickness_memory import _ModePageHost
        for mode in ("Normal", "Shift", "Wall Layers"):
            host = _ModePageHost()
            page = QWidget()
            host._add_density_mode_input(QVBoxLayout(page), mode, f"{mode}_dens", "Density")
            density = host.app.inputs[f"{mode}_dens"]
            thickness = host.app.inputs[f"{mode}_field_thickness"]
            row = density.parentWidget().layout()
            self.assertLess(row.indexOf(density), row.indexOf(thickness))
            self.assertEqual([], page.findChildren(QPushButton))

    def test_core_structure_cards_use_shared_density_thickness_style(self) -> None:
        from PySide6.QtWidgets import QLabel, QLineEdit, QPushButton
        from test_density_thickness_memory import _ModePageHost
        from ui_components.density_thickness_memory import initialize_density_thickness_memory
        from ui_components.fusion_card_builders import _sync_structure_density_mode
        host = _ModePageHost()
        button, field, label = QPushButton(), QLineEdit(), QLabel()
        initialize_density_thickness_memory(field, 42.0, 0.65)
        for active, expected_text in ((True, "42.0"), (False, "0.65")):
            _sync_structure_density_mode(host, button, field, label, active)
            self.assertEqual(density_thickness_mode_button_style(active, 11), button.styleSheet())
            self.assertEqual(expected_text, field.text())
            self.assertEqual("Density" if active else "Thickness", button.text())


if __name__ == "__main__":
    unittest.main()
