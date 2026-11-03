from __future__ import annotations

import unittest

import numpy as np

from constants import (
    PREVIEW_STORED_FIELD_POINT_BUDGET,
    PREVIEW_STREAMED_GENERATION_SLAB_TARGET_VOXELS,
)
from services.model_generation_context import build_model_generation_context
from services.model_generation_settings import resolve_generation_resolution
from services.model_mesh_parts import materialize_model_mesh
from services.model_service_constants import RETAIN_MESH_CHUNKS_KEY
from services.model_service_shape_fields import _boundary_layer_padding
from services.model_slab_pipeline import generate_model_streamed
from services.model_slab_pipeline import _build_plan
from services.preview_generation_policy import with_memory_optimized_preview
from services.streamed_generation_profile_constants import (
    STREAM_FINALIZATION_SECONDS_KEY,
    STREAM_MESH_SECONDS_KEY,
    STREAM_PLAN_SECONDS_KEY,
    STREAM_THRESHOLD_SECONDS_KEY,
)
from ui_components.main_window_generation_mixin import MainWindowGenerationMixin

FORCED_SLAB_TARGET_VOXELS = 600


class ChunkedPreviewMeshTest(unittest.TestCase):
    """Protect the low-RAM mesh-part preview contract."""

    def test_preview_retains_chunks_without_consolidated_mesh(self) -> None:
        model = _chunked_model()

        self.assertGreater(len(model.mesh_chunks), 1)
        self.assertEqual(0, len(model.vertices))
        self.assertEqual(0, len(model.faces))
        self.assertLessEqual(
            model.field_view_field.size,
            PREVIEW_STORED_FIELD_POINT_BUDGET,
        )
        for key in (
            STREAM_PLAN_SECONDS_KEY,
            STREAM_THRESHOLD_SECONDS_KEY,
            STREAM_MESH_SECONDS_KEY,
            STREAM_FINALIZATION_SECONDS_KEY,
        ):
            self.assertGreaterEqual(model.profile[key], 0.0)

    def test_default_preview_plan_is_always_progressive(self) -> None:
        values = with_memory_optimized_preview(_base_values())
        context = build_model_generation_context(values, _boundary_layer_padding)
        resolution = resolve_generation_resolution(values, None, None, False)
        plan = _build_plan(
            values, context, resolution,
            PREVIEW_STREAMED_GENERATION_SLAB_TARGET_VOXELS,
        )
        self.assertTrue(all(count > 1 for count in plan.partitions[0].counts))

    def test_preview_plan_honors_the_visual_point_budget(self) -> None:
        """P must not silently rebuild the unbounded production grid."""
        values = with_memory_optimized_preview(_base_values())
        context = build_model_generation_context(values, _boundary_layer_padding)
        resolution = resolve_generation_resolution(values, None, 120_000, True)

        plan = _build_plan(
            values, context, resolution,
            PREVIEW_STREAMED_GENERATION_SLAB_TARGET_VOXELS,
        )

        self.assertLessEqual(int(np.prod(plan.point_counts)), 120_000)

    def test_materialization_is_explicit_and_releases_chunks(self) -> None:
        model = _chunked_model()
        vertices, faces = materialize_model_mesh(model)

        self.assertGreater(len(vertices), 0)
        self.assertGreater(len(faces), 0)
        self.assertEqual((), model.mesh_chunks)
        self.assertIs(vertices, model.vertices)
        self.assertIs(faces, model.faces)
        self.assertTrue(np.all(_edge_counts(faces) == 2))

    def test_renderer_uses_every_exact_chunk_without_lod(self) -> None:
        model = _chunked_model()
        renderer = MainWindowGenerationMixin()
        renderer._build_pyvista_mesh(model)

        self.assertEqual(len(model.mesh_chunks), len(renderer.current_mesh_parts))
        self.assertEqual(0, len(model.vertices))
        self.assertEqual(
            sum(len(chunk.faces) for chunk in model.mesh_chunks),
            sum(mesh.n_cells for mesh in renderer.current_mesh_parts),
        )

    def test_export_materialization_keeps_exact_rendered_chunks(self) -> None:
        model = _chunked_model()
        renderer = MainWindowGenerationMixin()
        renderer.current_model = model
        renderer._build_pyvista_mesh(model)
        display_mesh = renderer.current_mesh

        renderer._materialize_current_model_mesh(rebuild_viewport=False)

        self.assertIs(display_mesh, renderer.current_mesh)
        self.assertEqual((), model.mesh_chunks)
        self.assertGreater(len(model.faces), 0)

    def test_generate_request_can_retain_chunks(self) -> None:
        values = _base_values()
        values[RETAIN_MESH_CHUNKS_KEY] = True
        model = _generate_chunked_model(values)

        self.assertGreater(len(model.mesh_chunks), 1)
        self.assertEqual(0, len(model.vertices))

    def test_streamed_bricks_are_reported_in_xyz_traversal_order(self) -> None:
        progress = []
        model = _generate_chunked_model(
            with_memory_optimized_preview(_base_values()),
            progress.append,
        )

        indices = [item.generation_index for item in progress]
        self.assertEqual(indices, sorted(indices))
        self.assertTrue(all(item.generation_total >= indices[-1] for item in progress))
        self.assertEqual(len(progress), len(model.mesh_chunks))
        self.assertTrue(all(item.model_bounds[4] < item.model_bounds[5] for item in progress))

    def test_xy_disk_partitions_report_progress_and_materialize_watertight(self) -> None:
        values = {**_base_values(), RETAIN_MESH_CHUNKS_KEY: True}
        context = build_model_generation_context(values, _boundary_layer_padding)
        resolution = resolve_generation_resolution(values, None, None, False)
        plan = _build_plan(values, context, resolution, 400)
        progress = []

        model = generate_model_streamed(
            "Normal", values, context, resolution, None, False,
            slab_target_voxels=400, mesh_chunk_reporter=progress.append,
        )
        _vertices, faces = materialize_model_mesh(model)

        self.assertGreater(plan.partitions[0].counts[0], 1)
        self.assertGreater(plan.partitions[0].counts[1], 1)
        # Empty blocks have no mesh to report; tighter tiles may expose them.
        self.assertGreater(len(progress), 0)
        self.assertLessEqual(len(progress), len(plan.partitions))
        self.assertAlmostEqual(0.30, model.stats.relative_density, places=3)
        self.assertTrue(np.all(_edge_counts(faces) == 2))


def _chunked_model():
    return _generate_chunked_model(
        with_memory_optimized_preview(_base_values())
    )


def _base_values() -> dict:
    return {
        "length": 6.0,
        "width": 6.0,
        "height": 6.0,
        "mesh": 0.25,
        "boundary": "Cuboid",
        "radius": 0.0,
        "cell": 2.0,
        "density": 30.0,
        "tpms": "Gyroid",
        "lattice_family": "tpms",
    }


def _generate_chunked_model(values: dict, reporter=None):
    context = build_model_generation_context(values, _boundary_layer_padding)
    resolution = resolve_generation_resolution(values, None, None, False)
    return generate_model_streamed(
        "Normal", values, context, resolution, None, False,
        slab_target_voxels=FORCED_SLAB_TARGET_VOXELS,
        mesh_chunk_reporter=reporter,
    )


def _edge_counts(faces: np.ndarray) -> np.ndarray:
    edges = np.concatenate(
        (faces[:, (0, 1)], faces[:, (1, 2)], faces[:, (2, 0)]),
        axis=0,
    )
    _, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    return counts


if __name__ == "__main__":
    unittest.main()
