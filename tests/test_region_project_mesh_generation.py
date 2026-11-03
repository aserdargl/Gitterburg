from __future__ import annotations

import unittest
from unittest.mock import patch

import numpy as np

from core.analysis import MeshStats
from services.model_entities import GeneratedModel
from services.region_project_domain import RegionRecipe
from services import region_project_mesh


class RegionProjectMeshGenerationTests(unittest.TestCase):
    """Regression tests for Region Studio structured region generation."""

    def test_region_model_generation_passes_required_result_arguments(self) -> None:
        for preview in (False, True):
            with patch.object(region_project_mesh, "_load_imported_geometry", return_value=_mesh_with_meter_bounds()):
                with patch.object(region_project_mesh, "_generate_model", return_value=_minimal_model()) as generate:
                    region_project_mesh.generate_region_model(RegionRecipe("R1", "part.stl", mesh=1.0), preview=preview)
            self.assertIsNone(generate.call_args.kwargs["cancel_check"])
            self.assertIs(preview, generate.call_args.kwargs["is_preview"])

    def test_region_model_generation_does_not_pass_removed_cad_mapping_values(self) -> None:
        recipe = RegionRecipe("R1", "part.stl", mesh=1.0, preserve_shell_thickness=0.35)
        with patch.object(region_project_mesh, "_load_imported_geometry", return_value=_mesh_with_meter_bounds()):
            with patch.object(region_project_mesh, "_generate_model", return_value=_minimal_model()) as generate:
                region_project_mesh.generate_region_model(recipe)
        values = generate.call_args.args[1]
        self.assertEqual(0.35, values["cad_preserve_shell_thickness"])
        for removed in ("cad_mapping", "cad_axis", "cad_shell_thickness"):
            self.assertNotIn(removed, values)

    def test_region_model_generation_passes_density_thickness_values(self) -> None:
        from services.model_service_constants import THICKNESS_CONTROL_MODE_KEY, FIELD_THICKNESS_KEY

        recipe = RegionRecipe("R1", "part.stl", mesh=1.0, thickness_control_mode="thickness", field_thickness=0.7)
        with patch.object(region_project_mesh, "_load_imported_geometry", return_value=_mesh_with_meter_bounds()):
            with patch.object(region_project_mesh, "_generate_model", return_value=_minimal_model()) as generate:
                region_project_mesh.generate_region_model(recipe)
        values = generate.call_args.args[1]
        self.assertEqual("thickness", values[THICKNESS_CONTROL_MODE_KEY])
        self.assertEqual(0.7, values[FIELD_THICKNESS_KEY])

    def test_region_model_passes_negative_geometry_value(self) -> None:
        """TPMS region generation must use the shared negative field path."""
        recipe = RegionRecipe("R1", "part.stl", mesh=1.0, parameters={"negative_geometry": True})
        captured: dict[str, object] = {}

        def fake_generate(_mode, values, **_kwargs):
            captured.update(values)
            return _minimal_model()

        with patch.object(region_project_mesh, "_load_imported_geometry", return_value=_mesh_with_meter_bounds()):
            with patch.object(region_project_mesh, "_generate_model", side_effect=fake_generate):
                region_project_mesh.generate_region_model(recipe)

        self.assertIs(captured["negative_geometry"], True)

    def test_explicit_input_scale_changes_bounds_not_unit_cell(self) -> None:
        """Explicit STL input scale must resize bounds while preserving user cell."""
        recipe = RegionRecipe("R1", "part.stl", cell=2.5, mesh=1.0, input_unit_scale=1000.0)
        mesh = _mesh_with_meter_bounds()
        captured: dict[str, object] = {}

        def fake_generate(_mode, values, **_kwargs):
            captured.update(values)
            return _minimal_model()

        with patch.object(region_project_mesh, "_load_imported_geometry", return_value=mesh):
            with patch.object(region_project_mesh, "_generate_model", side_effect=fake_generate):
                region_project_mesh.generate_region_model(recipe)

        self.assertEqual(10.0, captured["length"])
        self.assertEqual(20.0, captured["width"])
        self.assertEqual(30.0, captured["height"])
        self.assertEqual(2.5, captured["cell"])

    def test_region_model_translates_signed_field_bounds_with_mesh(self) -> None:
        """CAD placement must keep generated signed-field coordinates aligned with vertices."""
        recipe = RegionRecipe("R1", "part.stl", mesh=1.0)
        generated = _minimal_model()
        generated.grid_max = (10.0, 20.0, 30.0)

        with patch.object(region_project_mesh, "_load_imported_geometry", return_value=_offset_mesh()):
            with patch.object(region_project_mesh, "_generate_model", return_value=generated):
                model = region_project_mesh.generate_region_model(recipe)

        self.assertEqual((5.0, 6.0, 7.0), model.grid_min)
        self.assertEqual((15.0, 26.0, 37.0), model.grid_max)

    def test_region_model_full_generation_keeps_manual_mesh_unbounded(self) -> None:
        """Imported CAD full generate must not restore the old safety point budget."""
        recipe = RegionRecipe("R1", "part.stl", mesh=0.05, point_budget=123_456)
        mesh = _mesh_with_meter_bounds()
        captured: dict[str, object] = {}

        def fake_generate(_mode, _values, **kwargs):
            captured.update(kwargs)
            return _minimal_model()

        with patch.object(region_project_mesh, "_load_imported_geometry", return_value=mesh):
            with patch.object(region_project_mesh, "_generate_model", side_effect=fake_generate):
                region_project_mesh.generate_region_model(recipe)

        self.assertIsNone(captured["point_budget"])

    def test_region_model_full_generation_unbounded_when_forced(self) -> None:
        """force_large_grid must drop the safety budget for power users."""
        recipe = RegionRecipe("R1", "part.stl", mesh=0.001)
        mesh = _large_mesh()
        captured: dict[str, object] = {}

        def fake_generate(_mode, _values, **kwargs):
            captured.update(kwargs)
            return _minimal_model()

        with patch.object(region_project_mesh, "_load_imported_geometry", return_value=mesh):
            with patch.object(region_project_mesh, "_generate_model", side_effect=fake_generate):
                region_project_mesh.generate_region_model(recipe, force_large_grid=True)

        self.assertIsNone(captured["point_budget"])

    def test_region_model_preview_keeps_recipe_point_budget(self) -> None:
        """Imported CAD preview must keep a point budget so live preview stays bounded."""
        recipe = RegionRecipe("R1", "part.stl", mesh=0.05, point_budget=123_456)
        mesh = _mesh_with_meter_bounds()
        captured: dict[str, object] = {}

        def fake_generate(_mode, _values, **kwargs):
            captured.update(kwargs)
            return _minimal_model()

        with patch.object(region_project_mesh, "_load_imported_geometry", return_value=mesh):
            with patch.object(region_project_mesh, "_generate_model", side_effect=fake_generate):
                region_project_mesh.generate_region_model(recipe, preview=True)

        self.assertEqual(123_456, captured["point_budget"])


def _mesh_with_meter_bounds():
    points = np.array(
        [
            [0.0, 0.0, 0.0],
            [0.01, 0.0, 0.0],
            [0.0, 0.02, 0.0],
            [0.0, 0.0, 0.03],
        ],
        dtype=np.float32,
    )
    return _FakeGeometry(_FakeMesh(points))


def _large_mesh():
    points = np.array(
        [
            [0.0, 0.0, 0.0],
            [20.0, 0.0, 0.0],
            [0.0, 30.0, 0.0],
            [0.0, 0.0, 30.0],
        ],
        dtype=np.float32,
    )
    return _FakeGeometry(_FakeMesh(points))


def _offset_mesh():
    points = np.array([[5.0, 6.0, 7.0], [15.0, 6.0, 7.0], [5.0, 26.0, 7.0], [5.0, 6.0, 37.0]], dtype=np.float32)
    return _FakeGeometry(_FakeMesh(points))


def _minimal_model() -> GeneratedModel:
    return GeneratedModel(
        vertices=np.zeros((0, 3), dtype=np.float32),
        faces=np.zeros((0, 3), dtype=np.int32),
        stats=MeshStats(0.0, 1.0, 0.0, 0.0),
        thickness_field=0.0,
        visualization_field=None,
        visualization_label="",
        title="",
        description="",
        profile={},
        grid_min=(0.0, 0.0, 0.0),
        grid_max=(0.0, 0.0, 0.0),
        grid_shape=(1, 1, 1),
    )


class _FakeGeometry:
    def __init__(self, mesh, path="part.stl", name="part.stl"):
        self.path = path
        self.name = name
        self.mesh = mesh


class _FakeMesh:
    def __init__(self, points):
        self.points = np.asarray(points, dtype=np.float32)

    @property
    def bounds(self):
        mins = np.min(self.points, axis=0)
        maxs = np.max(self.points, axis=0)
        return (mins[0], maxs[0], mins[1], maxs[1], mins[2], maxs[2])

    def copy(self, deep=True):
        return _FakeMesh(self.points.copy())


if __name__ == "__main__":
    unittest.main()
