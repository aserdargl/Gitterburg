from __future__ import annotations

import unittest

import numpy as np

from core.analysis import MeshStats
from services.model_entities import GeneratedModel
from services.region_project_domain import RegionProject, RegionRecipe, TransitionRecipe
from services import region_project_interphase_builder


class RegionProjectInterphaseBuilderTests(unittest.TestCase):
    """Regression tests for contact interphase model construction."""

    def setUp(self) -> None:
        self._original_runner = region_project_interphase_builder.run_structured_interphase_worker

    def tearDown(self) -> None:
        region_project_interphase_builder.run_structured_interphase_worker = self._original_runner

    def test_structured_interphase_delegates_worker_and_positions_model(self) -> None:
        """Structured interphase generation must run through the worker boundary."""
        calls = []
        region_project_interphase_builder.run_structured_interphase_worker = _fake_structured_runner(calls)

        interphases = region_project_interphase_builder.generate_contact_interphases(_project(), _region_models())

        self.assertEqual(1, len(interphases))
        self.assertEqual("tpms", interphases[0]["family"])
        self.assertEqual("Gyroid", interphases[0]["structure"])
        self.assertEqual("Normal", calls[0]["mode"])
        np.testing.assert_allclose(interphases[0]["model"].vertices[0], np.array([0.9, 0.0, 0.0], dtype=np.float32))

    def test_generation_module_does_not_own_interphase_logic(self) -> None:
        from source_pipeline_fixtures import region_assembly_call

        project, models = _project(), _region_models()
        call = region_assembly_call("generate_contact_interphases", project, models)
        self.assertIs(project, call.args[0])
        self.assertIs(models, call.args[1])

    def test_builder_does_not_own_solid_interphase_mesh_logic(self) -> None:
        from unittest.mock import patch

        project = _project()
        project.transitions[0].interphase_family = "solid"
        project.transitions[0].interphase_structure = "Solid"
        expected = _model([[0, 0, 0], [0.2, 0, 0], [0, 1, 0]], "solid")
        with patch.object(region_project_interphase_builder, "generate_solid_interphase_model", return_value=expected) as generate:
            items = region_project_interphase_builder.generate_contact_interphases(project, _region_models())
        generate.assert_called_once()
        self.assertIs(expected, items[0]["model"])
        self.assertEqual("solid", items[0]["family"])

    def test_builder_does_not_own_material_metadata_logic(self) -> None:
        from unittest.mock import patch

        project = _project()
        with patch.object(region_project_interphase_builder, "apply_interphase_material_metadata") as apply, patch.object(region_project_interphase_builder, "run_structured_interphase_worker", side_effect=_fake_structured_runner([])):
            items = region_project_interphase_builder.generate_contact_interphases(project, _region_models())
        apply.assert_called_once()
        self.assertIs(items[0]["model"], apply.call_args.args[0])
        self.assertIs(project.transitions[0], apply.call_args.args[1])


def _project() -> RegionProject:
    return RegionProject(
        regions=[_region("left", "solid", "Solid"), _region("right", "tpms", "Gyroid")],
        transitions=[_transition()],
    )


def _region(name: str, family: str, structure: str) -> RegionRecipe:
    return RegionRecipe(name=name, input=f"{name}.step", family=family, structure=structure, mesh=12)


def _transition() -> TransitionRecipe:
    return TransitionRecipe(
        left="left",
        right="right",
        interphase_enabled=True,
        interphase_thickness=0.2,
        interphase_family="tpms",
        interphase_structure="Gyroid",
    )


def _region_models() -> dict[str, GeneratedModel]:
    return {
        "left": _model([[0, 0, 0], [1, 0, 0], [0, 1, 1]], "left"),
        "right": _model([[1, 0, 0], [2, 0, 0], [1, 1, 1]], "right"),
    }


def _fake_structured_runner(calls: list[dict]) -> object:
    def _runner(mode: str, values: dict, mesh: int, point_budget: int) -> GeneratedModel:
        calls.append({"mode": mode, "values": values, "mesh": mesh, "point_budget": point_budget})
        return _model([[0, 0, 0], [0.2, 0, 0], [0, 1, 0]], "worker")

    return _runner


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
        profile={},
        grid_min=(0.0, 0.0, 0.0),
        grid_max=(1.0, 1.0, 1.0),
        grid_shape=(1, 1, 1),
    )


if __name__ == "__main__":
    unittest.main()
