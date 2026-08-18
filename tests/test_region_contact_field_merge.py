from __future__ import annotations

import unittest

import numpy as np

from core.analysis import MeshStats
from services.model_entities import GeneratedModel
from services.region_contact_field_merge import merge_contact_region_models
from services.region_project_domain import RegionProject, RegionRecipe, TransitionRecipe


class RegionContactFieldMergeTests(unittest.TestCase):
    """Regression coverage for real CAD contact-field composition."""

    def test_selected_boolean_method_changes_generated_contact_geometry(self) -> None:
        """Union and difference must not collapse to the same concatenated meshes."""
        models = {"Left": _model(0.0, 1.0), "Right": _model(1.0, 2.0)}
        union = merge_contact_region_models(_project("Voxel Boolean Union"), models, [])
        difference = merge_contact_region_models(_project("Voxel Boolean Difference"), models, [])

        self.assertIsNotNone(union)
        self.assertIsNotNone(difference)
        self.assertGreater(union.stats.solid_volume, difference.stats.solid_volume)
        self.assertNotEqual(len(union.faces), len(difference.faces))

    def test_contact_merge_emits_one_sampled_field_and_region_ranges(self) -> None:
        """Merged CAD output must retain inspectable field data and region styling ranges."""
        result = merge_contact_region_models(
            _project("Polynomial Smooth Boolean / IQ Smooth Min"),
            {"Left": _model(0.0, 1.0), "Right": _model(1.0, 2.0)},
            [],
        )

        self.assertEqual(result.grid_shape, result.solid_signed_field.shape)
        self.assertEqual("regions", result.overlay_info["mode"])
        self.assertEqual(["Left", "Right"], [item["name"] for item in result.overlay_info["regions"]])
        self.assertEqual(1.0, result.profile["cad_contact_field_merge"])


def _project(method: str) -> RegionProject:
    regions = [RegionRecipe("Left", "left.step", mesh=0.1), RegionRecipe("Right", "right.step", mesh=0.1)]
    transition = TransitionRecipe("Left", "Right", method=method, contact_tolerance=0.2, parameters={"penetrating_region": "both"})
    return RegionProject(regions=regions, transitions=[transition])


def _model(lower: float, upper: float) -> GeneratedModel:
    field = _box_field()
    vertices, faces = _box_mesh(lower, upper)
    return GeneratedModel(vertices, faces, MeshStats(1.0, 0.0, 1.0, 6.0), 0.0, None, "", "region", "region", {}, (lower, 0.0, 0.0), (upper, 1.0, 1.0), field.shape, solid_signed_field=field)


def _box_field() -> np.ndarray:
    axis = np.linspace(-1.0, 1.0, 11, dtype=np.float32)
    x_values, y_values, z_values = np.meshgrid(axis, axis, axis, indexing="ij")
    return np.maximum.reduce((np.abs(x_values) - 0.75, np.abs(y_values) - 0.75, np.abs(z_values) - 0.75)).astype(np.float32)


def _box_mesh(lower: float, upper: float) -> tuple[np.ndarray, np.ndarray]:
    vertices = np.array([[lower, 0, 0], [upper, 0, 0], [upper, 1, 0], [lower, 1, 0], [lower, 0, 1], [upper, 0, 1], [upper, 1, 1], [lower, 1, 1]], dtype=np.float32)
    faces = np.array([[0, 1, 2], [0, 2, 3], [4, 6, 5], [4, 7, 6], [0, 4, 5], [0, 5, 1], [1, 5, 6], [1, 6, 2], [2, 6, 7], [2, 7, 3], [3, 7, 4], [3, 4, 0]], dtype=np.int32)
    return vertices, faces


if __name__ == "__main__":
    unittest.main()

