from __future__ import annotations

from pathlib import Path
import unittest

from services.model_service_constants import PLATE_MODES


class ModelPlateGeneratorBoundaryTest(unittest.TestCase):
    """Regression tests for the extracted plate model generator boundary."""

    def test_model_service_delegates_plate_modes(self) -> None:
        """Model service must delegate plate modes to the focused generator."""
        source = Path("services/model_service.py").read_text(encoding="utf-8")
        self.assertIn("generate_plate_model(mode, values, context, mesh_pts, point_budget", source)
        self.assertNotIn('if mode == "Waffle Slabs":', source)
        self.assertNotIn("_build_waffle_signed_field", source)

    def test_plate_modes_remain_declared(self) -> None:
        """Plate mode registry must keep the expected plate generators."""
        self.assertIn("Waffle Slabs", PLATE_MODES)
        self.assertIn("Folded Plate Structures", PLATE_MODES)


if __name__ == "__main__":
    unittest.main()

