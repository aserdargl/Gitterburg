from __future__ import annotations

from pathlib import Path
import unittest

from services.model_value_validator import normalized_boundary_layer_sides, validate_model_values


class ModelValueValidatorExtractionTest(unittest.TestCase):
    """Regression tests for the model value validator extraction."""

    def test_model_service_delegates_value_validation(self) -> None:
        """Model service must not own the full value validation function body."""
        source = Path("services/model_service.py").read_text(encoding="utf-8")
        self.assertIn("validate_model_values as _validate_values", source)
        self.assertNotIn("def _validate_values", source)
        self.assertNotIn("def _validate_boundary_layer_values", source)

    def test_density_thickness_validation_stays_available(self) -> None:
        """Thickness-control mode must still reject missing thickness."""
        values = _base_values()
        values["thickness_control_mode"] = "thickness"
        values["field_thickness"] = 0.0
        with self.assertRaisesRegex(ValueError, "Thickness must be greater than 0"):
            validate_model_values("Normal", values)

    def test_boundary_side_normalization_stays_single_source(self) -> None:
        """Boundary side normalization must remain available outside model service."""
        sides = normalized_boundary_layer_sides({"boundary_layer_sides": {}}, "Cylindrical")
        self.assertTrue(sides["radial"])
        self.assertFalse(sides["zmin"])

    def test_fdm_layer_thickness_validation_requires_positive_value(self) -> None:
        """Enabled FDM layer thickness must reject non-positive values."""
        values = _base_values()
        values.update({
            "fdm_enabled": True,
            "fdm_layer_thickness_enabled": True,
            "fdm_layer_thickness": 0.0,
        })
        with self.assertRaisesRegex(ValueError, "Layer thickness must be greater than 0"):
            validate_model_values("Normal", values)


def _base_values() -> dict[str, object]:
    return {
        "length": 10,
        "width": 10,
        "height": 10,
        "mesh": 10,
        "cell": 5,
        "density": 30,
        "boundary": "Cuboid",
        "radius": 0,
        "sandwich_enabled": False,
        "wall_layers_enabled": False,
        "boundary_layers_enabled": False,
    }


if __name__ == "__main__":
    unittest.main()
