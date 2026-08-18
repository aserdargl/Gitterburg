from __future__ import annotations

from pathlib import Path
import unittest

import numpy as np

from core.analysis import MeshStats
from services.model_result_assembler import ModelAssemblyInput, assemble_generated_model
from services.model_service_constants import FUSION_VOLUME_ORDER_KEY


class ModelResultAssemblerTest(unittest.TestCase):
    """Regression tests for generated model assembly."""

    def test_fusion_overlay_debug_and_profile_are_assembled(self) -> None:
        """Fusion metadata must stay available after moving result assembly."""
        result = assemble_generated_model(_input())

        self.assertEqual(result.overlay_info["axis"], "Y")
        self.assertEqual(result.overlay_info["boundaries"], [0.5])
        self.assertIn("S1=Gyroid", result.debug_label)
        self.assertEqual(result.profile["wall_total_thickness_mm"], 1.5)
        self.assertEqual(result.profile["wall_layer_thickness"], 0.2)
        self.assertEqual(result.profile["wall_layer_gap"], 0.3)
        self.assertEqual(result.profile["wall_layer_count"], 3)
        self.assertNotIn("wall_core_thickness", result.profile)
        self.assertIn("Wall Layers 3x0.2 mm gap=0.3 mm", result.description)
        self.assertEqual(result.profile["resolution_requested_mesh"], 10.0)

    def test_model_service_delegates_result_assembly(self) -> None:
        """Model service must not reintroduce inline result assembly."""
        source = Path("services/model_service.py").read_text(encoding="utf-8")
        self.assertIn("assemble_generated_model(", source)
        self.assertNotIn("overlay_info = {", source)
        self.assertNotIn("GeneratedModel(", source)

    def test_coordinate_off_fusion_keeps_sequential_material_order(self) -> None:
        """Automatic stacking must still paint later Fusion structures last."""
        input_data = _input()
        input_data.values.update({"core_layers_enabled": True, "core_layer_coordinates_enabled": False})

        result = assemble_generated_model(input_data)

        self.assertTrue(result.overlay_info[FUSION_VOLUME_ORDER_KEY])

    def test_fusion_visualization_uses_local_solid_fraction(self) -> None:
        """Model assembly must derive density colors from final solid occupancy."""
        result = assemble_generated_model(_input())

        self.assertEqual("Local Density (%)", result.visualization_label)
        self.assertEqual(result.field_view_field.shape, result.visualization_field.shape)
        self.assertEqual(0.0, float(np.min(result.visualization_field)))
        self.assertEqual(100.0, float(np.max(result.visualization_field)))

    def test_generated_twist_is_preserved_for_solid_volume_points(self) -> None:
        """Solid tetra points must receive the same generated twist as the surface."""
        input_data = _input()
        input_data.values.update({
            "twist_after_generated": True,
            "twist_system": "cartesian",
            "twist_components": {"z": 90.0},
        })

        result = assemble_generated_model(input_data)

        self.assertEqual("cartesian", result.solid_point_transform["system"])
        self.assertEqual(90.0, result.solid_point_transform["components"]["z"])


def _input() -> ModelAssemblyInput:
    field = np.ones((2, 2, 2), dtype=np.float32)
    axis = np.array([0.0, 1.0], dtype=np.float32)
    real_x, real_y, real_z = np.meshgrid(axis, axis, axis, indexing="ij", sparse=True)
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
        real_x=real_x,
        real_y=real_y,
        real_z=real_z,
        field_values=field,
        solid_signed_field=_signed_field(),
    )


def _values() -> dict:
    return {
        "fusion_axis": "Y",
        "wall_layers_enabled": True,
        "wall_total_thickness_mm": 1.5,
        "wall_layer_thickness": 0.2,
        "wall_layer_gap": 0.3,
        "wall_layer_count": 3,
        "boundary_layers_enabled": True,
        "boundary_layer_thickness": 0.05,
        "structures": [
            {"tpms": "Gyroid", "density": 20.0, "color": "#111111"},
            {"name": "Schwarz", "density": 30.0, "color": "#222222"},
        ],
    }


def _signed_field() -> np.ndarray:
    values = np.ones((2, 2, 2), dtype=np.float32)
    values[0, :, :] = -1.0
    return values


if __name__ == "__main__":
    unittest.main()
