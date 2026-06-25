from __future__ import annotations

from pathlib import Path
import unittest

from services.advanced_porous_mode_constants import GAUSSIAN_RANDOM_FIELD_MODE
from services.mesh_generation_warning import (
    mesh_generation_warning,
    should_check_mesh_generation_warning,
)


ROOT = Path(__file__).resolve().parents[1]


class MeshGenerationWarningTest(unittest.TestCase):
    """Regression tests for non-blocking expensive mesh warnings."""

    def test_low_spacing_large_sample_returns_warning_with_suggestion(self) -> None:
        """20 mm cube at 0.01 mm should warn without changing the request."""
        warning = mesh_generation_warning(_values(20.0, 0.01))

        self.assertIsNotNone(warning)
        assert warning is not None
        self.assertEqual(8_000_000_000, warning.requested_points)
        self.assertAlmostEqual(0.2, warning.recommended_spacing_mm)
        self.assertEqual(1_000_000, warning.recommended_points)

    def test_reasonable_spacing_does_not_warn(self) -> None:
        """Normal point counts should pass without a modal warning."""
        self.assertIsNone(mesh_generation_warning(_values(20.0, 0.5)))

    def test_preview_and_advanced_porous_skip_physical_warning(self) -> None:
        """Preview and advanced porous modes must not use this physical grid warning."""
        self.assertFalse(should_check_mesh_generation_warning("Normal", True))
        self.assertFalse(should_check_mesh_generation_warning(GAUSSIAN_RANDOM_FIELD_MODE, False))
        self.assertTrue(should_check_mesh_generation_warning("Normal", False))

    def test_main_generation_confirms_before_building_request(self) -> None:
        """Main generation must show the warning before building the request."""
        source = (ROOT / "ui_components/main_window_generation_mixin.py").read_text(encoding="utf-8")

        self.assertIn("if not self._confirm_expensive_mesh_request(mode, values, preview):", source)
        self.assertIn("show_message_box", source)
        self.assertIn("QMessageBox.StandardButton.Yes", source)


def _values(size: float, mesh: float) -> dict[str, float | str]:
    return {
        "length": size,
        "width": size,
        "height": size,
        "mesh": mesh,
        "boundary": "Cuboid",
    }


if __name__ == "__main__":
    unittest.main()

