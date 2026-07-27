from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from services.mesh_representation import (
    MESH_REPRESENTATION_KEY,
    SURFACE_MESH,
    TETRAHEDRAL_VOLUME,
)
from services.model_volume_mesh import (
    attach_requested_volume_mesh,
    generate_tetrahedral_model_mesh,
)
from services.result import Result
from services.tetra_interior_policy import ADAPTIVE_TETRA_INTERIOR_KEY
from services.tetrahedral_mesh_arrays import tetrahedral_mesh_arrays


class MeshRepresentationTest(unittest.TestCase):
    """Protect shared surface and tetrahedral generation semantics."""

    def test_surface_generation_does_not_create_volume_cells(self) -> None:
        model = SimpleNamespace()
        with patch("services.model_volume_mesh.generate_tetrahedral_model_mesh") as generator:
            result = attach_requested_volume_mesh(
                model, {MESH_REPRESENTATION_KEY: SURFACE_MESH}, False,
            )
        self.assertTrue(result.is_success)
        generator.assert_not_called()

    def test_tetrahedral_generation_attaches_real_volume_mesh(self) -> None:
        model = SimpleNamespace()
        volume = _tetra_mesh()
        with patch(
            "services.model_volume_mesh.generate_tetrahedral_model_mesh",
            return_value=Result.ok(volume),
        ) as generator:
            result = attach_requested_volume_mesh(
                model,
                {MESH_REPRESENTATION_KEY: TETRAHEDRAL_VOLUME},
                False,
                lambda: False,
            )
        self.assertIs(volume, result.value.volume_mesh)
        generator.assert_called_once()

    def test_preview_never_restores_expensive_volume_generation(self) -> None:
        with patch("services.model_volume_mesh.generate_tetrahedral_model_mesh") as generator:
            result = attach_requested_volume_mesh(
                SimpleNamespace(), {MESH_REPRESENTATION_KEY: TETRAHEDRAL_VOLUME}, True,
            )
        self.assertTrue(result.is_success)
        generator.assert_not_called()

    def test_disabled_adaptive_option_keeps_dense_volume_path(self) -> None:
        """Turning the option off must retain the existing signed-field mesher."""
        dense = Result.ok(_tetra_mesh())
        with patch(
            "services.model_volume_mesh._generate_dense_tetrahedral_mesh",
            return_value=dense,
        ) as dense_generator, patch(
            "services.model_volume_mesh._generate_adaptive_tetrahedral_mesh",
        ) as adaptive_generator:
            result = generate_tetrahedral_model_mesh(SimpleNamespace(), adaptive_interior=False)
        self.assertIs(dense.value, result.value)
        dense_generator.assert_called_once()
        adaptive_generator.assert_not_called()

    def test_enabled_adaptive_option_routes_to_constrained_mesher(self) -> None:
        """The checked option must select the constrained surface mesher."""
        volume = _tetra_mesh()
        with patch(
            "services.model_volume_mesh.generate_tetrahedral_model_mesh",
            return_value=Result.ok(volume),
        ) as generator:
            result = attach_requested_volume_mesh(
                SimpleNamespace(),
                {
                    MESH_REPRESENTATION_KEY: TETRAHEDRAL_VOLUME,
                    ADAPTIVE_TETRA_INTERIOR_KEY: True,
                },
                False,
            )
        self.assertTrue(result.is_success)
        self.assertTrue(generator.call_args.args[2])

    def test_tetrahedral_arrays_preserve_four_node_cells(self) -> None:
        result = tetrahedral_mesh_arrays(_tetra_mesh())
        self.assertTrue(result.is_success)
        points, cells = result.value
        self.assertEqual((4, 3), points.shape)
        self.assertEqual((1, 4), cells.shape)


def _tetra_mesh() -> SimpleNamespace:
    return SimpleNamespace(
        points=np.asarray([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]]),
        cells=np.asarray([4, 0, 1, 2, 3]),
        celltypes=np.asarray([10]),
        n_cells=1,
    )


if __name__ == "__main__":
    unittest.main()
