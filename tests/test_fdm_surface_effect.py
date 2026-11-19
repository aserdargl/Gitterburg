from __future__ import annotations

import unittest
from dataclasses import replace

import numpy as np
import pyvista as pv

from core.analysis import MeshStats
from services.fdm_surface_effect import apply_fdm_surface_effect
from services.mesh_chunk import MeshChunk
from services.model_entities import GeneratedModel


class FdmSurfaceEffectTest(unittest.TestCase):
    """Regression checks for FDM surface layer geometry."""

    def test_layer_thickness_controls_layer_count(self) -> None:
        """Smaller layer thickness must create more surface layers."""
        coarse = apply_fdm_surface_effect(_model(), _profile(layer=0.3)).metrics
        fine = apply_fdm_surface_effect(_model(), _profile(layer=0.15)).metrics

        self.assertGreater(fine["layer_count"], coarse["layer_count"])

    def test_nozzle_diameter_controls_xy_ridge_shift(self) -> None:
        """Larger nozzle diameter must increase XY ridge displacement."""
        narrow = apply_fdm_surface_effect(_model(), _profile(nozzle=0.2)).metrics
        wide = apply_fdm_surface_effect(_model(), _profile(nozzle=0.6)).metrics

        self.assertGreater(wide["max_xy_shift"], narrow["max_xy_shift"])
        self.assertGreaterEqual(wide["max_xy_shift"], 0.15)

    def test_original_model_is_not_modified(self) -> None:
        """FDM surface effect must preserve the original target model."""
        model = _model()
        original = model.vertices.copy()

        result = apply_fdm_surface_effect(model, _profile())

        np.testing.assert_allclose(model.vertices, original, atol=1e-6)
        self.assertFalse(np.allclose(result.model.vertices, original, atol=1e-6))

    def test_refined_thin_wall_keeps_closed_surface(self) -> None:
        mesh = pv.Box(bounds=(0, 1, 0, 1, 0, 0.1)).triangulate()
        model = replace(_model(), vertices=mesh.points, faces=mesh.regular_faces)

        result = apply_fdm_surface_effect(model, {**_profile(), "mesh_size": 0.2}).model

        surface = pv.PolyData.from_regular_faces(result.vertices, result.faces)
        self.assertEqual(0, surface.n_open_edges)
        self.assertTrue(np.all(surface.compute_cell_sizes().cell_data["Area"] > 0))
        self.assertAlmostEqual(mesh.bounds.z_max, surface.bounds.z_max)

    def test_refining_chunked_model_keeps_source_chunks(self) -> None:
        model = _model()
        chunk = MeshChunk(model.vertices, model.faces)
        model.mesh_chunks = (chunk,)
        model.vertices = np.empty((0, 3))
        model.faces = np.empty((0, 3), dtype=np.int32)

        result = apply_fdm_surface_effect(model, {**_profile(), "mesh_size": 0.2}).model

        self.assertIs(model.mesh_chunks[0], chunk)
        self.assertEqual(0, len(model.vertices))
        self.assertEqual((), result.mesh_chunks)
        self.assertGreater(len(result.faces), len(chunk.faces))


def _profile(layer: float = 0.2, nozzle: float = 0.4) -> dict[str, float]:
    return {"layer_thickness": layer, "nozzle_diameter": nozzle}


def _model() -> GeneratedModel:
    return GeneratedModel(
        vertices=np.asarray(
            [
                [0.0, 0.0, 0.05],
                [1.0, 0.0, 0.21],
                [0.0, 1.0, 0.49],
                [1.0, 1.0, 0.68],
            ],
            dtype=np.float32,
        ),
        faces=np.asarray([[0, 1, 2], [1, 3, 2]], dtype=np.int32),
        stats=MeshStats(0.0, 0.0, 0.0, 0.0),
        thickness_field=0.0,
        visualization_field=None,
        visualization_label="",
        title="Test Model",
        description="Test",
        profile={},
        grid_min=(0.0, 0.0, 0.0),
        grid_max=(1.0, 1.0, 1.0),
        grid_shape=(1, 1, 1),
    )


if __name__ == "__main__":
    unittest.main()
