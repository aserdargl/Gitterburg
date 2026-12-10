from __future__ import annotations

import unittest
from dataclasses import replace

import numpy as np
import pyvista as pv

from manifold3d import CrossSection

from core.analysis import MeshStats
from services.fdm_surface_effect import _rounded_bead_outline, apply_fdm_surface_effect
from services.mesh_chunk import MeshChunk
from services.model_entities import GeneratedModel


class FdmSurfaceEffectTest(unittest.TestCase):
    """Regression checks for nozzle deposition geometry."""

    def test_layer_thickness_controls_layer_count(self) -> None:
        """Smaller layer thickness must create more surface layers."""
        coarse = apply_fdm_surface_effect(_model(), _profile(layer=0.3)).metrics
        fine = apply_fdm_surface_effect(_model(), _profile(layer=0.15)).metrics

        self.assertGreater(fine["layer_count"], coarse["layer_count"])

    def test_nozzle_diameter_controls_rounded_bead_width_and_path_count(self) -> None:
        for nozzle, paths_per_layer in ((0.2, 5), (0.5, 2)):
            with self.subTest(nozzle=nozzle):
                result = apply_fdm_surface_effect(_model(), {
                    **_profile(layer=0.25, nozzle=nozzle), "mesh_size": 0.15,
                })
                surface = pv.PolyData.from_regular_faces(result.model.vertices, result.model.faces)
                self.assertEqual(0, surface.n_open_edges)
                self.assertEqual(4 * paths_per_layer, result.metrics["path_count"])
                outline = _rounded_bead_outline(nozzle, 0.25).to_polygons()[0]
                np.testing.assert_allclose(np.ptp(outline, axis=0), [nozzle, 0.25], atol=1e-6)
                corner = outline[(outline[:, 0] > nozzle * 0.85) & (outline[:, 1] < 0.25 * 0.35)]
                self.assertGreater(len(corner), 3)

    def test_side_walls_are_flush_and_infill_still_has_xy_grooves(self) -> None:
        model = apply_fdm_surface_effect(_model(), _profile(layer=0.25, nozzle=0.2)).model
        surface = pv.PolyData.from_regular_faces(model.vertices, model.faces)
        # Check the outer walls around the ends of the roads in both orientations.
        for z in (0.01, 0.24, 0.26, 0.49, 0.74, 0.99):
            for across in (0.1, 0.3, 0.5, 0.7, 0.9):
                x_hits, _ = surface.ray_trace((-1, across, z), (2, across, z))
                y_hits, _ = surface.ray_trace((across, -1, z), (across, 2, z))
                np.testing.assert_allclose(x_hits[[0, -1], 0], [0, 1], atol=1e-6)
                np.testing.assert_allclose(y_hits[[0, -1], 1], [0, 1], atol=1e-6)

        # At the top layer, roads run along Y. The gap is recessed at their seam.
        seam, _ = surface.ray_trace((0.3, 0.5, 2), (0.3, 0.5, 0.8), first_point=True)
        road, _ = surface.ray_trace((0.4, 0.5, 2), (0.4, 0.5, 0.8), first_point=True)
        self.assertAlmostEqual(1.0, road[2])
        self.assertLess(seam[2], road[2])

    def test_hole_is_preserved_through_every_layer(self) -> None:
        section = CrossSection.square((3, 3)) - CrossSection.square((1, 1)).translate((1, 1))
        mesh = section.extrude(0.7).to_mesh64()
        target = replace(_model(), vertices=mesh.vert_properties, faces=mesh.tri_verts)
        result = apply_fdm_surface_effect(target, _profile())
        surface = pv.PolyData.from_regular_faces(result.model.vertices, result.model.faces)
        hole_hits, _ = surface.ray_trace((1.5, 1.5, -1), (1.5, 1.5, 1))
        solid_hits, _ = surface.ray_trace((0.5, 0.5, -1), (0.5, 0.5, 1))
        self.assertEqual(0, len(hole_hits))
        self.assertGreater(len(solid_hits), 0)
        for z in (0.01, 0.19, 0.21, 0.39, 0.59, 0.69):
            for y in (1.2, 1.5, 1.8):
                wall_hit, _ = surface.ray_trace((1.5, y, z), (2.1, y, z), first_point=True)
                self.assertAlmostEqual(2.0, wall_hit[0])
        self.assertEqual(4, result.metrics["layer_count"])
        self.assertAlmostEqual(0.7, surface.bounds.z_max)

    def test_fdm_repairs_missing_faces_without_changing_the_source(self) -> None:
        model = _model()
        expected = apply_fdm_surface_effect(model, _profile())
        for missing_faces in (1, 2):
            with self.subTest(missing_faces=missing_faces):
                open_faces = model.faces[:-missing_faces].copy()
                source = replace(model, faces=open_faces.copy())
                result = apply_fdm_surface_effect(source, _profile())
                surface = pv.PolyData.from_regular_faces(result.model.vertices, result.model.faces)

                self.assertEqual(0, surface.n_open_edges)
                self.assertEqual(expected.metrics, result.metrics)
                self.assertAlmostEqual(expected.model.stats.solid_volume, result.model.stats.solid_volume)
                np.testing.assert_array_equal(source.faces, open_faces)

    def test_large_opening_cannot_be_sliced_as_solid(self) -> None:
        model = _model()
        mesh = CrossSection.circle(1, 12).extrude(1).to_mesh64()
        vertices, faces = np.asarray(mesh.vert_properties), np.asarray(mesh.tri_verts)
        faces = faces[~np.all(vertices[faces, 2] == 1, axis=1)]
        with self.assertRaisesRegex(ValueError, "closed solid"):
            apply_fdm_surface_effect(replace(model, vertices=vertices, faces=faces), _profile())

    def test_non_manifold_surface_cannot_be_sliced_as_solid(self) -> None:
        model = _model()
        faces = np.concatenate((model.faces, model.faces[:1]))
        with self.assertRaisesRegex(ValueError, "closed solid"):
            apply_fdm_surface_effect(replace(model, faces=faces), _profile())

    def test_original_model_is_not_modified(self) -> None:
        """FDM surface effect must preserve the original target model."""
        model = _model()
        original = model.vertices.copy()

        result = apply_fdm_surface_effect(model, _profile())

        np.testing.assert_allclose(model.vertices, original, atol=1e-6)
        self.assertGreater(len(result.model.vertices), len(original))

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
    mesh = pv.Box(bounds=(0, 1, 0, 1, 0, 1)).triangulate()
    return GeneratedModel(
        vertices=mesh.points,
        faces=mesh.regular_faces,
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
