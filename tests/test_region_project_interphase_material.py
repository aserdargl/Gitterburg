from __future__ import annotations

import unittest

import numpy as np

from core.analysis import MeshStats
from services.model_entities import GeneratedModel
from services.region_project_domain import TransitionRecipe
from services.region_project_interphase_material import (
    apply_interphase_material_metadata,
    interphase_material_name,
)


class RegionProjectInterphaseMaterialTests(unittest.TestCase):
    """Regression tests for interphase material metadata."""

    def test_apply_material_metadata_merges_profile_and_description(self) -> None:
        """Material metadata should preserve existing profile values."""
        model = _model()

        apply_interphase_material_metadata(model, _material_transition(), "circular")

        self.assertEqual("Ti64", model.profile["material_name"])
        self.assertEqual("keep", model.profile["existing"])
        self.assertIn("circular", model.description)
        self.assertIn("E=110000 MPa", model.description)

    def test_material_name_uses_default_for_empty_value(self) -> None:
        """Empty material names should fall back to the default name."""
        transition = TransitionRecipe(left="left", right="right", interphase_material_name="")

        self.assertEqual("Interphase", interphase_material_name(transition))


def _model() -> GeneratedModel:
    return GeneratedModel(
        vertices=np.asarray([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32),
        faces=np.asarray([[0, 1, 2]], dtype=np.int32),
        stats=MeshStats(0.5, 0.5, 1.0, 2.0),
        thickness_field=0.0,
        visualization_field=None,
        visualization_label="",
        title="model",
        description="base",
        profile={"existing": "keep"},
        grid_min=(0.0, 0.0, 0.0),
        grid_max=(1.0, 1.0, 1.0),
        grid_shape=(1, 1, 1),
    )


def _material_transition() -> TransitionRecipe:
    return TransitionRecipe(
        left="left",
        right="right",
        interphase_material_name="Ti64",
        interphase_elastic_modulus=110_000.0,
        interphase_poisson_ratio=0.34,
    )


if __name__ == "__main__":
    unittest.main()
