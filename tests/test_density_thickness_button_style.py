from pathlib import Path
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

    def test_standard_mode_rows_use_shared_density_thickness_style(self) -> None:
        """Normal, Shift, Auxetic, and Custom Field rows use one style helper."""
        source = Path("ui_components/mode_page_core_mixin.py").read_text(encoding="utf-8")
        row_block = source.split("def _add_density_mode_input", maxsplit=1)[1]
        row_block = row_block.split("def _fusion_method_specs", maxsplit=1)[0]

        self.assertIn("density_thickness_mode_button_style", source)
        self.assertIn("_density_thickness_mode_button_style(is_density)", source)
        self.assertNotIn("thickness_mode_style", source)
        self.assertNotIn("background:{C_BTN_RED}", source)
        self.assertLess(row_block.index("row.addWidget(field_label)"), row_block.index("row.addWidget(mode_button)"))
        self.assertLess(row_block.index("row.addWidget(density_input)"), row_block.index("row.addWidget(mode_button)"))

    def test_core_structure_cards_use_shared_density_thickness_style(self) -> None:
        """Core structure density/thickness buttons must not use merge styles."""
        source = Path("ui_components/fusion_card_builders.py").read_text(encoding="utf-8")

        self.assertIn("builder._density_thickness_mode_button_style(is_density)", source)
        self.assertNotIn("builder._merge_method_button_style(is_density)", source)


if __name__ == "__main__":
    unittest.main()

