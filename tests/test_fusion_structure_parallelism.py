from __future__ import annotations

import unittest
from unittest.mock import patch

import numpy as np

from services.generation_phase_profiler import GenerationPhaseProfiler
from services.model_service_fields import _build_sequential_merge


class FusionStructureParallelismTests(unittest.TestCase):
    """Verify parallel Fusion evaluation preserves canonical output."""

    def test_parallel_structure_evaluation_matches_serial_output(self) -> None:
        """Two workers must produce byte-identical merged scalar fields."""
        serial, _ = _evaluate_merge(worker_count=1)
        parallel, profile = _evaluate_merge(worker_count=2)

        for serial_field, parallel_field in zip(serial[:3], parallel[:3]):
            np.testing.assert_array_equal(serial_field, parallel_field)
        self.assertEqual(2.0, profile["fusion_structure_workers"])
        self.assertGreater(profile["fusion_structure_seconds"], 0.0)
        self.assertGreater(profile["fusion_structure_task_seconds"], 0.0)


def _evaluate_merge(worker_count: int):
    grids = _grids()
    profiler = GenerationPhaseProfiler()
    with patch(
        "services.fusion_structure_executor.fusion_structure_workers",
        return_value=worker_count,
    ):
        result = _build_sequential_merge(
            "Fusion", _structures(), [{"method": "smoothstep"}], "Z",
            *grids, [4.0, 4.0, 4.0], np.ones(grids[0].shape, dtype=bool),
            compute_backend_preference="cpu", profiler=profiler,
        )
    return result, profiler.snapshot()


def _grids() -> tuple[np.ndarray, ...]:
    axis = np.linspace(0.0, 4.0, 102, dtype=np.float32)
    real = np.meshgrid(axis, axis, axis, indexing="ij")
    phase = tuple((2.0 * np.pi * values).astype(np.float32) for values in real)
    return (*phase, *real)


def _structures() -> list[dict[str, object]]:
    return [
        {"name": "G", "family": "tpms", "tpms": "Gyroid", "cell": 1.0, "density": 30.0},
        {"name": "P", "family": "tpms", "tpms": "Primitive", "cell": 1.2, "density": 35.0},
    ]


if __name__ == "__main__":
    unittest.main()

