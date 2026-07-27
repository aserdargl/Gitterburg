from __future__ import annotations

import unittest

import numpy as np

from core.analysis import MeshStats
from services.hybrid_structure_metrics import HybridMetricsInput, calculate_hybrid_structure_metrics
from services.hybrid_structure_metrics_constants import (
    HYBRID_STRUCTURE_METRICS_KEY,
    METRIC_POROSITY_KEY,
    METRIC_SOLID_VOLUME_KEY,
    METRIC_SURFACE_AREA_KEY,
)
from services.model_service import generate_model
from services.tpms_morphology import TPMS_MORPHOLOGY_KEY, TPMS_SURFACE
from ui_components.hybrid_metrics_status_formatter import format_hybrid_metrics
from ui_components.generation_status_formatter import GenerationStatusFormatter, GenerationStatusInput


class HybridStructureMetricsTest(unittest.TestCase):
    """Regression checks for per-structure and combined Hybrid metrics."""

    def test_metrics_partition_volume_porosity_and_surface_area(self) -> None:
        """Structure metrics must partition the same final solid and mesh."""
        metrics = calculate_hybrid_structure_metrics(_metrics_input())
        self.assertEqual(2, len(metrics))
        self.assertAlmostEqual(8.0, sum(item[METRIC_SOLID_VOLUME_KEY] for item in metrics))
        self.assertAlmostEqual(1.0, sum(item[METRIC_SURFACE_AREA_KEY] for item in metrics))
        self.assertAlmostEqual(0.5, metrics[0][METRIC_POROSITY_KEY])
        self.assertAlmostEqual(0.5, metrics[1][METRIC_POROSITY_KEY])

    def test_status_lists_combined_and_each_structure_metrics(self) -> None:
        """The yellow status bar text must include all requested Hybrid metrics."""
        metrics = calculate_hybrid_structure_metrics(_metrics_input())
        profile = {HYBRID_STRUCTURE_METRICS_KEY: metrics}
        text = format_hybrid_metrics(profile, MeshStats(0.5, 0.5, 8.0, 1.0), {})
        self.assertTrue(text.startswith("Combined:"))
        self.assertIn("Combined: Solid Volume=8.0000 mm^3", text)
        self.assertIn("Thickness Avg~0.667 mm [0.4-0.8]", text)
        self.assertIn("S1 (Gyroid): Solid Volume=2.6667 mm^3", text)
        self.assertIn("S2 (Schwarz P):", text)

    def test_surface_metrics_do_not_restore_negative_phase_volume(self) -> None:
        """Hybrid Surface metrics must report no material-filled labyrinth."""
        input_data = _metrics_input()
        input_data.values[TPMS_MORPHOLOGY_KEY] = TPMS_SURFACE
        metrics = calculate_hybrid_structure_metrics(input_data)
        self.assertTrue(all(item[METRIC_SOLID_VOLUME_KEY] == 0.0 for item in metrics))
        self.assertTrue(all(item[METRIC_POROSITY_KEY] == 1.0 for item in metrics))

    def test_generated_hybrid_profile_keeps_per_structure_metrics(self) -> None:
        """Final Hybrid generation must persist metrics for the status formatter."""
        model = generate_model("Hybrid", _generation_values(), mesh_pts_override=8)
        metrics = model.profile.get(HYBRID_STRUCTURE_METRICS_KEY, [])
        self.assertEqual(2, len(metrics))
        self.assertNotIn("physical_thickness_mm", model.profile)
        self.assertAlmostEqual(model.stats.solid_volume, sum(item[METRIC_SOLID_VOLUME_KEY] for item in metrics))
        self.assertAlmostEqual(model.stats.surface_area, sum(item[METRIC_SURFACE_AREA_KEY] for item in metrics), places=4)
        status = GenerationStatusFormatter().status_text(_status_input(model))
        self.assertTrue(status.startswith("Combined:"))

    def test_generated_hybrid_surface_remains_zero_thickness(self) -> None:
        """The shared Surface selection must also control Hybrid generation."""
        values = _generation_values()
        values[TPMS_MORPHOLOGY_KEY] = TPMS_SURFACE
        for structure in values["structures"]:
            structure[TPMS_MORPHOLOGY_KEY] = TPMS_SURFACE
        model = generate_model("Hybrid", values, mesh_pts_override=8)
        metrics = model.profile.get(HYBRID_STRUCTURE_METRICS_KEY, [])
        self.assertEqual(0.0, model.stats.solid_volume)
        self.assertIsNone(model.solid_signed_field)
        self.assertTrue(all(item[METRIC_POROSITY_KEY] == 1.0 for item in metrics))


def _metrics_input() -> HybridMetricsInput:
    real_x, real_y, real_z = _grids()
    signed = np.ones(real_x.shape, dtype=np.float32)
    signed[0, 0, :] = -1.0
    signed[1:, 0, :] = -1.0
    vertices, faces = _surface_mesh()
    return HybridMetricsInput(_values(), signed, np.ones(signed.shape, dtype=bool), real_x, real_y, real_z, vertices, faces, MeshStats(0.5, 0.5, 8.0, 1.0), (0.4, 0.8))


def _grids() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return np.meshgrid(
        np.asarray([0.0, 0.5, 1.0], dtype=np.float32),
        np.asarray([0.0, 1.0], dtype=np.float32),
        np.asarray([0.0, 1.0], dtype=np.float32),
        indexing="ij",
    )


def _surface_mesh() -> tuple[np.ndarray, np.ndarray]:
    vertices = np.asarray([[0.25, 0, 0], [0.25, 1, 0], [0.25, 0, 1], [0.75, 0, 0], [0.75, 1, 0], [0.75, 0, 1]], dtype=np.float32)
    faces = np.asarray([[0, 1, 2], [3, 4, 5]], dtype=np.int32)
    return vertices, faces


def _values() -> dict:
    return {
        "merge_axis": "X",
        "merge_regions": [{"boundary_position": 0.5}],
        "structures": [
            {"name": "S1", "tpms": "Gyroid", "thickness_control_mode": "thickness"},
            {"name": "S2", "tpms": "Schwarz P", "thickness_control_mode": "density"},
        ],
    }


def _generation_values() -> dict:
    return {
        "length": 4.0, "width": 4.0, "height": 4.0, "mesh": 1.0,
        "cell": 2.0, "density": 30.0, "boundary": "Cuboid", "radius": 0.0,
        "sandwich_enabled": False, "wall_layers_enabled": False, "boundary_layers_enabled": False,
        "merge_axis": "X", "merge_regions": [{"method": "smoothstep", "boundary_position": 0.5}],
        "structures": [
            {"name": "S1", "family": "tpms", "tpms": "Gyroid", "density": 30.0, "thickness_control_mode": "density", "field_thickness": 1.0},
            {"name": "S2", "family": "tpms", "tpms": "Schwarz P", "density": 40.0, "thickness_control_mode": "thickness", "field_thickness": 0.4},
        ],
    }


def _status_input(model) -> GenerationStatusInput:
    stats_format = "Model: {title} | Description: {description} | Density: {density:.2f}% | Porosity: {porosity:.2f}% | Surface Area: {area:.3f} mm^2 | Solid Volume: {volume:.4f} mm^3"
    return GenerationStatusInput(model, stats_format, model.description, False, True, {})


if __name__ == "__main__":
    unittest.main()
