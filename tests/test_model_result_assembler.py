from __future__ import annotations

from pathlib import Path
import unittest

import numpy as np

from core.analysis import MeshStats
from services.model_result_assembler import ModelAssemblyInput, assemble_generated_model


class ModelResultAssemblerTest(unittest.TestCase):
    """Regression tests for generated model assembly."""

    def test_fusion_overlay_debug_and_profile_are_assembled(self) -> None:
        """Fusion metadata must stay available after moving result assembly."""
        result = assemble_generated_model(_input())

        self.assertEqual(result.overlay_info["axis"], "Y")
        self.assertEqual(result.overlay_info["boundaries"], [0.5])
        self.assertIn("S1=Gyroid", result.debug_label)
        self.assertEqual(result.profile["wall_total_thickness_mm"], 1.5)
        self.assertEqual(result.profile["wall_outer_thickness"], 0.2)
        self.assertEqual(result.profile["wall_inner_thickness"], 0.4)
        self.assertTrue(result.profile["wall_fill_void_material"])
        self.assertNotIn("wall_core_thickness", result.profile)
        self.assertIn("Wall Layers total~1.5 mm outer=0.2 mm inner=0.4 mm", result.description)
        self.assertEqual(result.profile["resolution_requested_mesh"], 10.0)

    def test_model_service_delegates_result_assembly(self) -> None:
        """Model service must not reintroduce inline result assembly."""
        source = Path("services/model_service.py").read_text(encoding="utf-8")
        self.assertIn("assemble_generated_model(", source)
        self.assertNotIn("overlay_info = {", source)
        self.assertNotIn("GeneratedModel(", source)


def _input() -> ModelAssemblyInput:
    field = np.ones((2, 2, 2), dtype=np.float32)
    coords = np.array([0.0, 1.0], dtype=np.float32)
    return ModelAssemblyInput(
        mode="Fusion",
        values=_values(),
        vertices=np.array([[0.0, 0.0, 0.0]], dtype=float),
        faces=np.array([[0, 0, 0]], dtype=int),
        stats=MeshStats(0.5, 0.5, 1.0, 2.0),
        thickness_field=1.0,
        visualization_field=None,
        visualization_label="",
        description="test",
        timings={"total": 1.0},
        sandwich_enabled=True,
        sandwich_thickness=0.3,
        sandwich_panel_visual_scalar=1.2,
        wall_layer_parts={"outer": {}},
        mesh_points=10,
        mesh_spacing_mm=None,
        dims=np.array([1.0, 1.0, 1.0], dtype=float),
        point_counts=np.array([10, 10, 10], dtype=int),
        point_budget=None,
        real_x=coords,
        real_y=coords,
        real_z=coords,
        field_values=field,
    )


def _values() -> dict:
    return {
        "fusion_axis": "Y",
        "wall_layers_enabled": True,
        "wall_total_thickness_mm": 1.5,
        "wall_outer_thickness": 0.2,
        "wall_inner_thickness": 0.4,
        "wall_fill_void_material": True,
        "boundary_layers_enabled": True,
        "boundary_layer_thickness": 0.05,
        "structures": [
            {"tpms": "Gyroid", "color": "#111111"},
            {"name": "Schwarz", "color": "#222222"},
        ],
    }


if __name__ == "__main__":
    unittest.main()
