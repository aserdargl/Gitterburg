from __future__ import annotations

from pathlib import Path
import unittest

import numpy as np

from services.model_thickness_resolver import ThicknessDependencies, ThicknessInput, resolve_model_thickness


class ModelThicknessResolverTest(unittest.TestCase):
    """Regression tests for extracted thickness resolution."""

    def test_density_mode_resolves_threshold_and_description(self) -> None:
        """Density-controlled modes must keep the old threshold description."""
        result = resolve_model_thickness(_input({"density": 42.0}), _dependencies())
        self.assertEqual(42.0, result.thickness_field)
        self.assertEqual("rho=42.0% | C=42 | Sheet", result.description)

    def test_non_tpms_density_does_not_report_tpms_coefficient(self) -> None:
        """Non-TPMS families must not inherit the TPMS C result."""
        result = resolve_model_thickness(_input({"density": 42.0, "lattice_family": "lattice"}), _dependencies())
        self.assertEqual("rho=42.0% | Sheet", result.description)

    def test_visualization_falls_back_to_field_variation(self) -> None:
        """Implicit field variation should remain the fallback visualization."""
        result = resolve_model_thickness(_input({"density": 42.0}), _dependencies())
        np.testing.assert_allclose(result.visualization_field, np.array([0.0, 2.0], dtype=np.float32))

    def test_model_service_delegates_thickness_resolution(self) -> None:
        """Model service must not reintroduce inline thickness branching."""
        source = Path("services/model_service.py").read_text(encoding="utf-8")
        self.assertIn("resolve_model_thickness(", source)
        self.assertNotIn("def thickness_for_values", source)
        self.assertNotIn('elif mode == "Gradient":', source)


def _input(values: dict) -> ThicknessInput:
    field = np.array([0.0, 2.0], dtype=np.float32)
    return ThicknessInput(
        mode="Normal",
        values=values,
        field_values=field,
        existing_thickness_field=None,
        visualization_field=None,
        visualization_label="Density Gradient",
        description=None,
        mask=np.array([True, True]),
        real_x=field,
        real_y=field,
        real_z=field,
        object_real_z=field,
        eval_real_x=field,
        eval_real_y=field,
        eval_real_z=field,
        lengths=[1.0, 1.0, 1.0],
        boundary_type="Cuboid",
        radius_value=0.0,
        imported_geometry=None,
        sandwich_enabled=False,
        sandwich_thickness=0.0,
    )


def _dependencies() -> ThicknessDependencies:
    return ThicknessDependencies(
        threshold_for_density=lambda density: float(density),
        gradient_coordinates=lambda *_args: {},
        physical_thickness_threshold=lambda *_args: 0.0,
        outward_sandwich_signed_field=lambda *_args: np.array([1.0, 1.0]),
        sandwich_panel_density_pct=lambda *_args: 30.0,
        normalized_boundary_layer_sides=lambda *_args: {},
    )


if __name__ == "__main__":
    unittest.main()

