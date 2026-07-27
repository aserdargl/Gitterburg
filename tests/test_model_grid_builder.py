from __future__ import annotations

from pathlib import Path
import unittest

import numpy as np

from services.model_generation_context import ModelGenerationContext
from services.model_grid_builder import LOCAL_CELL_SIZE_LABEL, build_model_grid


class ModelGridBuilderTest(unittest.TestCase):
    """Regression tests for extracted model grid construction."""

    def test_cell_pitch_gradient_grid_keeps_local_cell_size_visualization(self) -> None:
        """Cell-pitch gradient grids must keep the old visualization field."""
        grid = build_model_grid(
            "Gradient",
            _cell_pitch_values(),
            _context(),
            mesh_points=8,
            point_budget=None,
        )

        self.assertEqual(LOCAL_CELL_SIZE_LABEL, grid.visualization_label)
        self.assertIsInstance(grid.visualization_field, np.ndarray)
        self.assertEqual(tuple(grid.point_counts), grid.visualization_field.shape)

    def test_model_service_delegates_non_plate_grid_building(self) -> None:
        """Model service must not own the non-plate mode grid branch."""
        source = Path("services/model_service.py").read_text(encoding="utf-8")
        self.assertIn("build_model_grid(mode, values, context, mesh_pts, point_budget, mesh_spacing_mm)", source)
        self.assertNotIn('elif mode == "Graded":', source)

    def test_core_layers_grid_uses_structure_cell_size(self) -> None:
        """Core Layers grid must derive cell size from structure cards."""
        grid = build_model_grid(
            "Core Layers",
            {"cell": 9.0, "structures": [{"cell": 4.0}, {"cell": 2.0}]},
            _context(),
            mesh_points=4,
            point_budget=None,
        )

        self.assertEqual(2.0, grid.cell_size)
        self.assertEqual([5.0, 6.0, 7.0], grid.dims)

    def test_fusion_core_grid_uses_structure_cell_size(self) -> None:
        """Core-enabled Fusion must not return to the removed global cell path."""
        grid = build_model_grid(
            "Fusion",
            {"cell": 9.0, "core_layers_enabled": True, "structures": [{"cell": 4.0}, {"cell": 2.0}]},
            _context(),
            mesh_points=4,
            point_budget=None,
        )

        self.assertEqual(2.0, grid.cell_size)

    def test_core_layers_volume_grid_centers_size_on_entered_center(self) -> None:
        """Core Layers explicit volumes must not return to origin-corner sizing."""
        grid = build_model_grid(
            "Core Layers",
            {"cell": 9.0, "structures": [_centered_core_structure(0.0)]},
            _context(lengths=[10.0, 10.0, 10.0]),
            mesh_points=4,
            point_budget=None,
        )

        self.assertEqual(-5.0, float(np.min(grid.real_x)))
        self.assertEqual(5.0, float(np.max(grid.real_x)))
        self.assertEqual(-5.0, float(np.min(grid.real_y)))
        self.assertEqual(5.0, float(np.max(grid.real_y)))

    def test_core_layers_volume_grid_allows_negative_center_coordinates(self) -> None:
        """Core Layers explicit center values must be real coordinates."""
        grid = build_model_grid(
            "Core Layers",
            {"cell": 9.0, "structures": [_centered_core_structure(-10.0)]},
            _context(lengths=[10.0, 10.0, 10.0]),
            mesh_points=4,
            point_budget=None,
        )

        self.assertEqual(-15.0, float(np.min(grid.real_x)))
        self.assertEqual(-5.0, float(np.max(grid.real_x)))

    def test_spacing_drives_point_counts_by_physical_size(self) -> None:
        """Mesh spacing must resolve grid points from millimeter extents."""
        grid = build_model_grid(
            "Normal",
            {"cell": 10.0},
            _context(),
            mesh_points=10,
            point_budget=None,
            mesh_spacing_mm=0.5,
        )

        self.assertEqual([20, 24, 28], grid.point_counts.tolist())


def _context(lengths: list[float] | None = None) -> ModelGenerationContext:
    lengths = lengths or [10.0, 12.0, 14.0]
    return ModelGenerationContext(
        lengths=lengths,
        sandwich_enabled=False,
        sandwich_thickness=0.0,
        boundary_type="Cuboid",
        radius_value=0.0,
        boundary_layer_pad=(0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
        grid_lengths=lengths,
        object_offset=(0.0, 0.0, 0.0),
    )


def _centered_core_structure(center: float) -> dict[str, float]:
    return {
        "cell": 2.0,
        "center_x": center,
        "center_y": center,
        "center_z": center,
        "length_x": 10.0,
        "width_y": 10.0,
        "height": 10.0,
    }


def _cell_pitch_values() -> dict:
    return {
        "cell": 2.0,
        "gradient_mode": "cell_pitch",
        "grad_x": True,
        "grad_y": False,
        "grad_z": True,
        "x_start": 4.0,
        "x_end": 5.0,
        "y_start": 3.0,
        "y_end": 4.0,
        "z_start": 7.0,
        "z_end": 8.0,
        "height": 14.0,
    }


if __name__ == "__main__":
    unittest.main()
