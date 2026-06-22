from __future__ import annotations

from pathlib import Path
import unittest

import numpy as np

from core.analysis import MeshStats
from services.model_entities import GeneratedModel
from services.region_project_domain import RegionProject, RegionRecipe
from services.region_project_model_assembler import (
    assemble_region_project_model,
    clone_generated_model,
    replace_region_in_project_model,
)


class RegionProjectModelAssemblerTests(unittest.TestCase):
    """Regression tests for region project model assembly boundaries."""

    def test_assembler_combines_regions_with_overlay_ranges(self) -> None:
        """Assembler must combine region meshes and preserve region metadata."""
        project = _project()
        model = assemble_region_project_model(project, _region_models(), [])

        self.assertEqual(6, len(model.vertices))
        np.testing.assert_array_equal(model.faces, np.array([[0, 1, 2], [3, 4, 5]], dtype=np.int32))
        self.assertEqual("A=solid:Solid | B=tpms:Gyroid", model.description)
        self.assertEqual([0, 1], [item["start"] for item in model.overlay_info["regions"]])
        np.testing.assert_array_equal(model.field_view_field, np.array([1, 1, 1, 2, 2, 2], dtype=np.float32))

    def test_replace_region_updates_only_requested_range(self) -> None:
        """Replacing one region must keep the rest of the assembled model intact."""
        project = _project()
        model = assemble_region_project_model(project, _region_models(), [])
        replacement = _model([[9, 0, 0], [10, 0, 0], [9, 1, 0]], "replacement")

        updated = replace_region_in_project_model(model, project, 1, replacement)

        np.testing.assert_array_equal(updated.faces, np.array([[0, 1, 2], [3, 4, 5]], dtype=np.int32))
        np.testing.assert_array_equal(updated.vertices[3:], replacement.vertices)
        self.assertEqual([0, 1], [item["start"] for item in updated.overlay_info["regions"]])

    def test_clone_generated_model_is_independent(self) -> None:
        """Cloned model arrays and metadata must not alias the original."""
        original = _model([[0, 0, 0], [1, 0, 0], [0, 1, 0]], "A")
        original.profile["nested"] = {"value": 1}

        cloned = clone_generated_model(original)
        cloned.vertices[0, 0] = 99
        cloned.profile["nested"]["value"] = 2

        self.assertEqual(0, original.vertices[0, 0])
        self.assertEqual(1, original.profile["nested"]["value"])

    def test_generation_module_does_not_own_assembly_logic(self) -> None:
        """Generation orchestration must not reintroduce model assembly internals."""
        source = Path("services/region_project_generation.py").read_text(encoding="utf-8")
        self.assertIn("assemble_region_project_model(", source)
        self.assertNotIn("def replace_region_in_project_model", source)
        self.assertNotIn("_aggregate_model_stats", source)


def _project() -> RegionProject:
    return RegionProject(
        regions=[
            RegionRecipe(name="A", input="a.step", family="solid", structure="Solid", density=20.0),
            RegionRecipe(name="B", input="b.step", family="tpms", structure="Gyroid", density=40.0),
        ],
    )


def _region_models() -> dict[str, GeneratedModel]:
    return {
        "A": _model([[0, 0, 0], [1, 0, 0], [0, 1, 0]], "A"),
        "B": _model([[2, 0, 0], [3, 0, 0], [2, 1, 0]], "B"),
    }


def _model(vertices: list[list[float]], title: str) -> GeneratedModel:
    return GeneratedModel(
        vertices=np.asarray(vertices, dtype=np.float32),
        faces=np.array([[0, 1, 2]], dtype=np.int32),
        stats=MeshStats(0.5, 0.5, 1.0, 2.0),
        thickness_field=0.0,
        visualization_field=None,
        visualization_label="",
        title=title,
        description=title,
        profile={"resolution_applied_points": 3.0},
        grid_min=(0.0, 0.0, 0.0),
        grid_max=(1.0, 1.0, 1.0),
        grid_shape=(1, 1, 1),
    )


if __name__ == "__main__":
    unittest.main()
