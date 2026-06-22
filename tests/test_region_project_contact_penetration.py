from __future__ import annotations

from pathlib import Path
import unittest

import numpy as np

from core.analysis import MeshStats
from services.model_entities import GeneratedModel
from services.region_project_domain import RegionProject, RegionRecipe, TransitionRecipe
from services import region_project_contact_penetration


class RegionProjectContactPenetrationTests(unittest.TestCase):
    """Regression tests for the isolated contact penetration service."""

    def setUp(self) -> None:
        self._original_axis = region_project_contact_penetration._contact_axis
        self._original_selection = region_project_contact_penetration._penetrating_region_selection
        self._original_penetrate = region_project_contact_penetration._penetrate_model_vertices

    def tearDown(self) -> None:
        region_project_contact_penetration._contact_axis = self._original_axis
        region_project_contact_penetration._penetrating_region_selection = self._original_selection
        region_project_contact_penetration._penetrate_model_vertices = self._original_penetrate

    def test_apply_contact_penetrations_delegates_selected_sides(self) -> None:
        """Service must apply contact penetration to the sides selected by transition settings."""
        calls = []
        region_project_contact_penetration._contact_axis = lambda _left, _right: np.array([1.0, 0.0, 0.0], dtype=np.float32)
        region_project_contact_penetration._penetrating_region_selection = lambda _transition, _left, _right: "both"
        region_project_contact_penetration._penetrate_model_vertices = _record_penetration(calls)

        region_project_contact_penetration.apply_contact_penetrations(_project(), _region_models())

        self.assertEqual([True, False], [call["positive_side"] for call in calls])
        self.assertEqual([0.2, 0.2], [call["tolerance"] for call in calls])

    def test_generation_module_does_not_own_contact_or_overlap_logic(self) -> None:
        """Generation orchestration must not reintroduce contact or dead overlap helpers."""
        source = Path("services/region_project_generation.py").read_text(encoding="utf-8")
        self.assertIn("apply_contact_penetrations(", source)
        self.assertNotIn("def _apply_contact_penetrations", source)
        self.assertNotIn("def _region_overlap_vertex_field", source)
        self.assertNotIn("_points_inside_model", source)


def _record_penetration(calls: list[dict]) -> object:
    def _penetrate(
        _model: GeneratedModel,
        _axis: np.ndarray,
        tolerance: float,
        _method_key: str,
        _params: dict,
        *,
        positive_side: bool,
    ) -> None:
        calls.append({"tolerance": tolerance, "positive_side": positive_side})

    return _penetrate


def _project() -> RegionProject:
    return RegionProject(
        regions=[
            RegionRecipe(name="left", input="left.step"),
            RegionRecipe(name="right", input="right.step"),
        ],
        transitions=[
            TransitionRecipe(left="left", right="right", contact_tolerance=0.2, parameters={"penetrating_region": "both"}),
        ],
    )


def _region_models() -> dict[str, GeneratedModel]:
    return {
        "left": _model([[0, 0, 0], [1, 0, 0], [0, 1, 0]]),
        "right": _model([[1, 0, 0], [2, 0, 0], [1, 1, 0]]),
    }


def _model(vertices: list[list[float]]) -> GeneratedModel:
    return GeneratedModel(
        vertices=np.asarray(vertices, dtype=np.float32),
        faces=np.array([[0, 1, 2]], dtype=np.int32),
        stats=MeshStats(0.5, 0.5, 1.0, 2.0),
        thickness_field=0.0,
        visualization_field=None,
        visualization_label="",
        title="region",
        description="region",
        profile={},
        grid_min=(0.0, 0.0, 0.0),
        grid_max=(1.0, 1.0, 1.0),
        grid_shape=(1, 1, 1),
    )


if __name__ == "__main__":
    unittest.main()
