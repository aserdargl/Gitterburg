from __future__ import annotations

import unittest
from unittest.mock import patch

import numpy as np

from services.model_mesh_parts import materialize_model_mesh
from services.model_service import generate_model
from services.model_generation_context import build_model_generation_context
from services.model_generation_settings import resolve_generation_resolution
from services.model_service_constants import STREAMED_GENERATION_REQUESTED_KEY
from services.model_service_shape_fields import _boundary_layer_padding
from services.model_slab_pipeline import generate_model_streamed, streaming_supported


def _values():
    return {
        "length": 6.0,
        "width": 6.0,
        "height": 6.0,
        "mesh": 0.5,
        "boundary": "Cuboid",
        "radius": 0.0,
        "cell": 2.0,
        "density": 30.0,
        "tpms": "Gyroid",
        "lattice_family": "tpms",
    }


def _gradient_values():
    values = _values()
    values.pop("density")
    values.update({
        "gradient_mode": "density",
        "gradient_coord_system": "cartesian",
        "grad_x": True,
        "grad_y": True,
        "grad_z": True,
        "x_start": 20.0,
        "x_middle": 85.0,
        "x_end": 80.0,
        "y_start": 25.0,
        "y_middle": 45.0,
        "y_end": 75.0,
        "z_start": 30.0,
        "z_middle": 65.0,
        "z_end": 70.0,
    })
    return values


def _surface_area(vertices, faces):
    a = vertices[faces[:, 1]] - vertices[faces[:, 0]]
    b = vertices[faces[:, 2]] - vertices[faces[:, 0]]
    cross = np.cross(a, b)
    return float(np.sum(0.5 * np.sqrt(np.sum(cross.astype(np.float64) ** 2, axis=1))))


def _edge_counts(faces):
    edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]], axis=0)
    edges = np.sort(edges, axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    return counts


class SlabPipelineEquivalenceTests(unittest.TestCase):
    def _streamed(self, values, slab_target_voxels, mode="Normal"):
        context = build_model_generation_context(values, _boundary_layer_padding)
        resolution = resolve_generation_resolution(values, None, None, False)
        model = generate_model_streamed(mode, values, context, resolution, None, False, slab_target_voxels=slab_target_voxels)
        materialize_model_mesh(model)
        return model

    def test_streaming_supported_for_plain_lattice(self):
        self.assertTrue(streaming_supported("Normal", _values()))
        self.assertTrue(streaming_supported("Normal", {**_values(), "sandwich_enabled": True}))
        self.assertTrue(streaming_supported("Gradient", _gradient_values()))
        self.assertFalse(streaming_supported("Gradient", {**_gradient_values(), "gradient_mode": "cell_pitch"}))
        self.assertFalse(streaming_supported("Gradient", {**_gradient_values(), "gradient_helical_enabled": True, "gradient_helical_soft": True}))

    def test_wall_layers_center_gap_supports_density_and_thickness_streaming(self):
        density = {**_values(), "center_gap_enabled": True, "center_gap_mm": 0.1}
        thickness = {**density, "thickness_control_mode": "thickness", "field_thickness": 0.5}
        self.assertTrue(streaming_supported("Wall Layers", density))
        self.assertTrue(streaming_supported("Wall Layers", thickness))

    def test_center_gap_many_slabs_matches_single_slab(self):
        values = {**_values(), "center_gap_enabled": True, "center_gap_mm": 0.1}
        single = self._streamed(dict(values), slab_target_voxels=10_000_000, mode="Wall Layers")
        many = self._streamed(dict(values), slab_target_voxels=400, mode="Wall Layers")
        self.assertAlmostEqual(many.stats.relative_density, single.stats.relative_density, delta=0.01)
        self.assertAlmostEqual(_surface_area(many.vertices, many.faces), _surface_area(single.vertices, single.faces), delta=_surface_area(single.vertices, single.faces) * 0.08)

    def test_stats_match_full_pipeline(self):
        values = _values()
        full = generate_model("Normal", dict(values))
        streamed = self._streamed(dict(values), slab_target_voxels=400)  # force many slabs
        self.assertIn("C=", streamed.description)

        self.assertAlmostEqual(streamed.stats.relative_density, full.stats.relative_density, delta=0.01)
        self.assertAlmostEqual(streamed.stats.porosity, full.stats.porosity, delta=0.01)
        self.assertAlmostEqual(streamed.stats.solid_volume, full.stats.solid_volume, delta=full.stats.solid_volume * 0.03)

    def test_gradient_many_slabs_matches_full_pipeline(self):
        values = _gradient_values()
        full = generate_model("Gradient", dict(values))
        streamed = self._streamed(dict(values), slab_target_voxels=400, mode="Gradient")

        self.assertAlmostEqual(streamed.stats.relative_density, full.stats.relative_density, delta=0.01)
        self.assertAlmostEqual(
            _surface_area(streamed.vertices, streamed.faces),
            _surface_area(full.vertices, full.faces),
            delta=_surface_area(full.vertices, full.faces) * 0.05,
        )
        self.assertEqual(full.description, streamed.description)
        self.assertIsInstance(streamed.thickness_field, np.ndarray)

    def test_gradient_parallel_mesh_matches_serial_mesh(self):
        values = _gradient_values()
        with patch(
            "services.model_slab_pipeline.gradient_parallel_workers",
            return_value=1,
        ):
            serial = self._streamed(
                dict(values), slab_target_voxels=400, mode="Gradient",
            )
        parallel = self._streamed(
            dict(values), slab_target_voxels=400, mode="Gradient",
        )

        self.assertEqual(serial.grid_shape, parallel.grid_shape)
        np.testing.assert_array_equal(serial.faces, parallel.faces)
        np.testing.assert_allclose(serial.vertices, parallel.vertices)

    def test_gradient_streaming_does_not_restore_full_grid_generation(self):
        values = {
            **_gradient_values(),
            "length": 20.0, "width": 20.0, "height": 20.0,
            "mesh": 0.1,
            STREAMED_GENERATION_REQUESTED_KEY: True,
        }
        marker = object()
        with patch("services.tiled_model_generation.maybe_generate_tiled_model", return_value=marker) as streamed:
            with patch("services.model_service.build_model_grid", side_effect=AssertionError("old full-grid path")):
                model = generate_model("Gradient", values, is_preview=False)
        self.assertIs(marker, model)
        streamed.assert_called_once()

    def test_surface_area_close_and_watertight(self):
        values = _values()
        full = generate_model("Normal", dict(values))
        streamed = self._streamed(dict(values), slab_target_voxels=400)

        self.assertGreater(streamed.vertices.shape[0], 0)
        self.assertAlmostEqual(
            _surface_area(streamed.vertices, streamed.faces),
            _surface_area(full.vertices, full.faces),
            delta=_surface_area(full.vertices, full.faces) * 0.05,
        )
        self.assertTrue(np.all(_edge_counts(streamed.faces) == 2))

    def test_fine_spacing_many_slabs_remains_watertight(self):
        values = {
            **_values(),
            "length": 1.0, "width": 1.0, "height": 1.0,
            "cell": 0.5, "mesh": 0.01,
        }
        streamed = self._streamed(values, slab_target_voxels=100_000)

        self.assertGreater(len(streamed.faces), 0)
        self.assertTrue(np.all(_edge_counts(streamed.faces) == 2))

    def test_single_slab_matches_full_grid_shape(self):
        values = _values()
        streamed = self._streamed(dict(values), slab_target_voxels=10_000_000)  # one slab
        self.assertEqual(streamed.grid_shape, (12, 12, 12))

    def test_streamed_generation_reports_real_slab_progress(self):
        values = _values()
        context = build_model_generation_context(values, _boundary_layer_padding)
        resolution = resolve_generation_resolution(values, None, None, False)
        stages = []
        generate_model_streamed(
            "Normal", values, context, resolution, None, False,
            slab_target_voxels=400, stage_reporter=stages.append,
        )
        self.assertTrue(any(stage.startswith("stream threshold brick ") for stage in stages))
        self.assertTrue(any(stage.startswith("stream mesh brick ") for stage in stages))
        self.assertEqual("completed", stages[-1])


if __name__ == "__main__":
    unittest.main()
