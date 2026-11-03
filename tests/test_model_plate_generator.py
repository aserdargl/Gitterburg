from __future__ import annotations

import unittest

from services.model_service_constants import PLATE_MODES


class ModelPlateGeneratorBoundaryTest(unittest.TestCase):
    """Regression tests for the extracted plate model generator boundary."""

    def test_model_service_delegates_plate_modes(self) -> None:
        from unittest.mock import patch
        from services import model_service
        from source_pipeline_fixtures import model_values

        for mode in PLATE_MODES:
            expected = object()
            with patch.object(model_service, "generate_plate_model", return_value=expected) as generate:
                result = model_service.generate_model(mode, model_values() | dict(plate_thickness=0.4, rib_width=0.3, rib_depth=0.5, spacing_x=2, spacing_y=2, fold_count=2, fold_amplitude=0.5, shell_rise=1), mesh_pts_override=9)
            self.assertIs(result, expected)
            self.assertEqual(mode, generate.call_args.args[0])
            self.assertEqual(9, generate.call_args.args[3])
            self.assertEqual((4.0, 4.0, 4.0), tuple(generate.call_args.args[2].lengths))

    def test_plate_modes_remain_declared(self) -> None:
        """Plate mode registry must keep the expected plate generators."""
        self.assertIn("Waffle Slabs", PLATE_MODES)
        self.assertIn("Folded Plate Structures", PLATE_MODES)


if __name__ == "__main__":
    unittest.main()

