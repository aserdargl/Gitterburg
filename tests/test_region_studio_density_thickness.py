from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtWidgets import QApplication

from services.model_service_constants import FIELD_THICKNESS_KEY
from ui_components.region_studio_controls_mixin import RegionStudioControlsMixin


ROOT = Path(__file__).resolve().parents[1]


class RegionStudioDensityThicknessTest(unittest.TestCase):
    """Regression checks for CAD region density/thickness controls."""

    def test_region_card_uses_density_thickness_toggle(self) -> None:
        """CAD region cards must not return to the old density-only control."""
        source = (ROOT / "ui_components" / "region_studio_contacts_mixin.py").read_text(encoding="utf-8")
        sync_source = (ROOT / "ui_components" / "region_studio_visual_sync_mixin.py").read_text(encoding="utf-8")

        self.assertIn("_region_studio_density_thickness_control(recipe)", source)
        self.assertIn('"density_mode": density["mode"]', source)
        self.assertIn("recipe.thickness_control_mode = self._region_studio_control_thickness_mode(control)", sync_source)
        self.assertIn("recipe.field_thickness = self._region_studio_control_field_thickness(control)", sync_source)
        self.assertNotIn('_region_studio_labeled_spin("Density", 0.0, 100.0, recipe.density', source)

    def test_cad_labeled_controls_keep_input_above_range(self) -> None:
        """CAD labeled boxes must render label, input, then range text."""
        source = (ROOT / "ui_components" / "region_studio_controls_mixin.py").read_text(encoding="utf-8")

        spin_block = source.split("def _region_studio_labeled_spin", maxsplit=1)[1]
        spin_block = spin_block.split("def _region_studio_density_thickness_control", maxsplit=1)[0]
        self.assertLess(spin_block.index("box_layout.addWidget(spin)"), spin_block.index("box_layout.addWidget(range_label)"))
        self.assertIn("button.setFixedSize(82, 16)", source)

    def test_cad_density_button_stays_after_input_stack(self) -> None:
        """CAD density/thickness button must not push the spinbox below other inputs."""
        source = (ROOT / "ui_components" / "region_studio_controls_mixin.py").read_text(encoding="utf-8")

        block = source.split("def _region_studio_density_thickness_control", maxsplit=1)[1]
        block = block.split("def _region_studio_density_thickness_button", maxsplit=1)[0]
        self.assertIn('control["box"].layout().addWidget(mode_button)', block)
        self.assertNotIn('control["box"].layout().insertWidget(0, mode_button)', block)
        self.assertNotIn('control["box"].layout().removeWidget(control["label"])', block)

    def test_cad_wall_control_stays_on_basic_input_row(self) -> None:
        """CAD Cell, density/thickness, Mesh, and Wall inputs must share one row."""
        source = (ROOT / "ui_components" / "region_studio_contacts_mixin.py").read_text(encoding="utf-8")

        self.assertIn('for widget in (cell["box"], density["box"], mesh["box"], wall["box"])', source)
        self.assertNotIn("mapping_row = QHBoxLayout()", source)

    def test_first_density_to_thickness_switch_uses_one_mm_default(self) -> None:
        """Switching a 30 percent density region to thickness must show 1 mm."""
        QApplication.instance() or QApplication([])
        host = RegionStudioControlsMixin()
        recipe = SimpleNamespace(density=30.0)

        control = host._region_studio_density_thickness_control(recipe)
        host._region_studio_toggle_density_thickness(control, False)

        self.assertEqual(30.0, control["density_value"])
        self.assertEqual(1.0, control[FIELD_THICKNESS_KEY])
        self.assertEqual(1.0, control["input"].value())


if __name__ == "__main__":
    unittest.main()
