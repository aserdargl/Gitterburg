from __future__ import annotations

import unittest
from math import tau

import numpy as np

from services.import_preview_mesh import load_region_import_preview
from services.model_field_evaluator import FieldEvaluationInput, _lattice_phase_coordinates
from services.region_attachment import attach_region
from services.region_attachment_constants import ATTACHMENT_TOUCH
from services.region_attachment_request import RegionAttachmentRequest
from services.region_geometry_spec import axis_box_geometry
from services.region_project_domain import RegionProject, RegionRecipe
from services.region_project_generation import generate_region_project
from services.region_project_mesh import mesh_region_recipe_diagnostics


class RegionGeometrySourceTests(unittest.TestCase):
    def test_procedural_box_uses_normal_region_preview_path(self) -> None:
        recipe = _recipe("tpms")
        preview = load_region_import_preview((recipe,))
        self.assertGreater(preview.mesh.n_cells, 0)
        self.assertEqual("R2", preview.overlay_info["regions"][0]["name"])

    def test_procedural_box_diagnostics_report_closed_surface(self) -> None:
        diagnostics = mesh_region_recipe_diagnostics(_recipe("solid"))
        self.assertTrue(diagnostics["closed"])
        self.assertEqual(0, diagnostics["open_edges"])

    def test_tpms_phase_uses_global_millimeter_origin(self) -> None:
        x_phase, _, _ = _lattice_phase_coordinates(_field_input("tpms"))
        np.testing.assert_allclose([tau], x_phase)

    def test_lattice_phase_uses_global_millimeter_origin(self) -> None:
        x_phase, _, _ = _lattice_phase_coordinates(_field_input("lattice"))
        np.testing.assert_allclose([tau], x_phase)

    def test_touch_attachment_generates_nonempty_periodic_model(self) -> None:
        project = RegionProject(regions=[_coarse_parent()])
        request = RegionAttachmentRequest("X+", ATTACHMENT_TOUCH, (4.0, 4.0, 4.0))
        attach_region(project, 0, request)
        model = generate_region_project(project, preview=True)
        self.assertGreater(len(model.faces), 0)


def _recipe(family: str) -> RegionRecipe:
    geometry = axis_box_geometry((10.0, 0.0, 0.0), (14.0, 6.0, 8.0))
    return RegionRecipe("R2", "", family=family, geometry=geometry, phase_origin_mm=(10.0, 0.0, 0.0))


def _coarse_parent() -> RegionRecipe:
    geometry = axis_box_geometry((0.0, 0.0, 0.0), (4.0, 4.0, 4.0))
    return RegionRecipe("R1", "", geometry=geometry, cell=2.0, mesh=1.0, point_budget=50_000)


def _field_input(family: str) -> FieldEvaluationInput:
    zero = np.zeros(1, dtype=np.float32)
    values = {"cell": 2.0, "phase_origin_mm": (2.0, 0.0, 0.0)}
    return FieldEvaluationInput(
        "Normal", values, family, lambda *_: zero,
        zero, zero, zero, zero, zero, zero, zero, zero, zero,
        [1.0, 1.0, 1.0], np.ones(1, dtype=bool),
    )


if __name__ == "__main__":
    unittest.main()
