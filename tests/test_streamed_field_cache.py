from __future__ import annotations

import unittest
from unittest.mock import patch

import numpy as np

from services.model_generation_context import build_model_generation_context
from services.model_generation_settings import resolve_generation_resolution
from services.compute_backend_constants import (
    COMPUTE_BACKEND_CPU,
    COMPUTE_BACKEND_PREFERENCE_KEY,
)
from services.model_service_constants import RETAIN_MESH_CHUNKS_KEY
from services.model_service_shape_fields import _boundary_layer_padding
from services import model_slab_pipeline
from services.streamed_field_cache import StreamedFieldCache
from services.persistent_streamed_field_store import (
    PERSISTENT_STREAMED_FIELD_STORE,
)
from services.streamed_generation_profile_constants import (
    GRADIENT_MESH_EXTRACT_SECONDS_KEY,
    GRADIENT_SAMPLE_CACHE_HITS_KEY,
    GRADIENT_SIGNED_SECONDS_KEY,
    GRADIENT_THRESHOLD_SECONDS_KEY,
    GRADIENT_VIEW_SECONDS_KEY,
    STREAM_FIELD_CACHE_BYTES_KEY,
    STREAM_FIELD_CACHE_HITS_KEY,
    STREAM_FIELD_CACHE_MISSES_KEY,
    STREAM_PERSISTENT_CACHE_HITS_KEY,
)

_TEST_CACHE_LIMIT_BYTES = 64 * 1024 * 1024
_TEST_SLAB_TARGET_VOXELS = 600


class StreamedFieldCacheTest(unittest.TestCase):
    """Protect memory-bounded reuse of threshold-pass scalar fields."""

    def setUp(self) -> None:
        PERSISTENT_STREAMED_FIELD_STORE.clear()

    def test_persistent_reuse_does_not_retain_coordinate_grids(self) -> None:
        """Keep scalar reuse after the per-request coordinate grid is released."""
        import gc
        from types import SimpleNamespace
        import weakref

        values = np.ones(4, dtype=np.float32)
        grid = SimpleNamespace(coordinates=np.ones(64, dtype=np.float32))
        cache = StreamedFieldCache(1024, namespace="field-only")
        self.assertTrue(cache.store(0, values, grid=grid))
        persistent = PERSISTENT_STREAMED_FIELD_STORE.get("field-only", 0)
        self.assertIs(persistent.values, values)
        self.assertIsNone(persistent.grid)
        self.assertEqual(values.nbytes, PERSISTENT_STREAMED_FIELD_STORE.stored_bytes)
        reference = weakref.ref(grid.coordinates)
        self.assertEqual(values.nbytes, cache.ram_bytes)
        del grid
        gc.collect()
        self.assertIsNone(reference())
        self.assertIsNone(cache.take(0).grid)
        reused = StreamedFieldCache(1024, namespace="field-only").take(0)
        self.assertIs(reused.values, values)

    def test_parallel_stores_respect_one_shared_budget(self) -> None:
        """Concurrent partition inserts cannot exceed the scalar-field budget."""
        from concurrent.futures import ThreadPoolExecutor

        values = np.ones(4, dtype=np.float32)
        cache = StreamedFieldCache(values.nbytes)
        with ThreadPoolExecutor(max_workers=8) as executor:
            stored = list(executor.map(lambda index: cache.store(index, values), range(32)))
        self.assertEqual(32, sum(stored))
        self.assertEqual(31, cache.spilled_count)
        self.assertEqual(values.nbytes, cache.ram_bytes)
        self.assertEqual(32 * values.nbytes, cache.stored_bytes)
        cache.close()

    def test_cache_records_hits_and_respects_the_byte_limit(self) -> None:
        cache = StreamedFieldCache(16)
        values = np.ones(4, dtype=np.float32)

        self.assertTrue(cache.store(0, values))
        self.assertTrue(cache.store(1, values))
        self.assertIsNotNone(cache.take(0))
        self.assertIsNotNone(cache.take(1))
        self.assertIsNone(cache.take(2))
        self.assertEqual((2, 1), (cache.hits, cache.misses))
        cache.close()

    def test_generation_reuses_each_threshold_field_once(self) -> None:
        values, context, resolution = _generation_input()
        plan = model_slab_pipeline._build_plan(
            values, context, resolution, _TEST_SLAB_TARGET_VOXELS,
        )
        original = model_slab_pipeline._partition_field

        with (
            patch.object(model_slab_pipeline, "_partition_field", wraps=original) as evaluate,
            patch.object(
                model_slab_pipeline,
                "streamed_field_cache_limit_bytes",
                return_value=_TEST_CACHE_LIMIT_BYTES,
            ),
        ):
            model = model_slab_pipeline.generate_model_streamed(
                "Normal", values, context, resolution, None, False,
                slab_target_voxels=_TEST_SLAB_TARGET_VOXELS,
            )

        self.assertLess(evaluate.call_count, 2 * len(plan.partitions))
        self.assertEqual(len(plan.partitions), model.profile[STREAM_FIELD_CACHE_HITS_KEY])
        self.assertEqual(
            len(plan.partitions),
            model.profile[STREAM_FIELD_CACHE_MISSES_KEY],
        )
        self.assertGreater(model.profile[STREAM_FIELD_CACHE_BYTES_KEY], 0)

    def test_gradient_reuses_base_fields_across_requests(self) -> None:
        """Changing only Gradient endpoints must reuse the persistent base field."""
        values, context, resolution = _gradient_generation_input()
        first = model_slab_pipeline.generate_model_streamed(
            "Gradient", values, context, resolution, None, False,
            slab_target_voxels=_TEST_SLAB_TARGET_VOXELS,
        )
        updated = {**values, "x_start": 15.0, "x_end": 85.0}
        with patch.object(
            model_slab_pipeline,
            "_partition_field",
            wraps=model_slab_pipeline._partition_field,
        ) as evaluate:
            second = model_slab_pipeline.generate_model_streamed(
                "Gradient", updated, context, resolution, None, False,
                slab_target_voxels=_TEST_SLAB_TARGET_VOXELS,
            )

        self.assertEqual(0, evaluate.call_count)
        self.assertGreater(second.profile[STREAM_PERSISTENT_CACHE_HITS_KEY], 0)
        self.assertEqual(1.0, second.profile[GRADIENT_SAMPLE_CACHE_HITS_KEY])
        for key in (
            GRADIENT_THRESHOLD_SECONDS_KEY,
            GRADIENT_SIGNED_SECONDS_KEY,
            GRADIENT_MESH_EXTRACT_SECONDS_KEY,
            GRADIENT_VIEW_SECONDS_KEY,
        ):
            self.assertIn(key, first.profile)


def _generation_input():
    values = {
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
        COMPUTE_BACKEND_PREFERENCE_KEY: COMPUTE_BACKEND_CPU,
        RETAIN_MESH_CHUNKS_KEY: True,
    }
    context = build_model_generation_context(values, _boundary_layer_padding)
    resolution = resolve_generation_resolution(values, None, None, False)
    return values, context, resolution


def _gradient_generation_input():
    values, context, resolution = _generation_input()
    values = {
        **values,
        "grad_x": True,
        "gradient_coord_system": "cartesian",
        "gradient_mode": "density",
        "x_start": 20.0,
        "x_end": 80.0,
    }
    values.pop(RETAIN_MESH_CHUNKS_KEY)
    return values, context, resolution


if __name__ == "__main__":
    unittest.main()
