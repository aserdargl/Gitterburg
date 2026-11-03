from __future__ import annotations

import unittest

import numpy as np

from services.compute_backend_constants import (
    COMPUTE_BACKEND_CPU,
    COMPUTE_BACKEND_OPENCL,
    COMPUTE_BACKEND_PREFERENCE_KEY,
    CPU_STREAMED_COMPUTE_BACKEND,
)
from services.field_compute_backend_selector import FieldComputeBackendSelector
from services.compute_backend_policy import is_accelerated_compute_backend
from services.result import Result


class _BackendStub:
    def __init__(
        self,
        identifier: str,
        label: str,
        available: bool,
    ) -> None:
        self.identifier = identifier
        self.label = label
        self.available = available
        self.warmup_calls = 0

    def supports(self, _mode, _values, _family) -> bool:
        return True

    def warmup(self) -> Result[str]:
        self.warmup_calls += 1
        if self.available:
            return Result.ok(self.label)
        return Result.fail(f"{self.label} unavailable")

    def evaluate_field(self, _grid, _values):
        return Result.ok(np.zeros(1, dtype=np.float32))

    def evaluate_signed_field(self, _grid, _values, _threshold, _gap):
        values = np.zeros(1, dtype=np.float32)
        return Result.ok((values, values))


class FieldComputeBackendSelectorTest(unittest.TestCase):
    """Protect central Auto, explicit backend, and CPU fallback behavior."""

    def test_auto_falls_from_cuda_to_opencl(self) -> None:
        cuda = _BackendStub("cuda", "CUDA", False)
        opencl = _BackendStub("opencl", "OpenCL", True)
        selector = FieldComputeBackendSelector((cuda, opencl))

        selection = selector.select("Normal", {}, "tpms")

        self.assertEqual("OpenCL", selection.label)
        self.assertIs(opencl, selection.backend)

    def test_explicit_opencl_does_not_probe_cuda(self) -> None:
        cuda = _BackendStub("cuda", "CUDA", True)
        opencl = _BackendStub("opencl", "OpenCL", True)
        selector = FieldComputeBackendSelector((cuda, opencl))
        values = {COMPUTE_BACKEND_PREFERENCE_KEY: COMPUTE_BACKEND_OPENCL}

        selection = selector.select("Normal", values, "tpms")

        self.assertIs(opencl, selection.backend)
        self.assertEqual(0, cuda.warmup_calls)

    def test_cpu_preference_never_initializes_gpu(self) -> None:
        cuda = _BackendStub("cuda", "CUDA", True)
        selector = FieldComputeBackendSelector((cuda,))
        values = {COMPUTE_BACKEND_PREFERENCE_KEY: COMPUTE_BACKEND_CPU}

        selection = selector.select("Normal", values, "tpms")

        self.assertEqual(CPU_STREAMED_COMPUTE_BACKEND, selection.label)
        self.assertIsNone(selection.backend)
        self.assertEqual(0, cuda.warmup_calls)

    def test_unavailable_gpu_backends_fall_back_to_cpu(self) -> None:
        cuda = _BackendStub("cuda", "CUDA", False)
        opencl = _BackendStub("opencl", "OpenCL", False)
        selector = FieldComputeBackendSelector((cuda, opencl))

        selection = selector.select("Normal", {}, "tpms")

        self.assertEqual(CPU_STREAMED_COMPUTE_BACKEND, selection.label)
        self.assertIsNone(selection.backend)

    def test_same_runtime_backends_are_warmed_independently(self) -> None:
        first = _BackendStub("cuda", "CUDA", False)
        second = _BackendStub("cuda", "CUDA", True)
        selector = FieldComputeBackendSelector((first, second))

        selection = selector.select("Normal", {}, "lattice")

        self.assertIs(second, selection.backend)
        self.assertEqual(1, first.warmup_calls)
        self.assertEqual(1, second.warmup_calls)

    def test_old_cuda_request_path_cannot_return(self):
        for legacy in (False, True):
            cuda = _BackendStub("cuda", "CUDA", True)
            selector = FieldComputeBackendSelector((cuda,))
            selection = selector.select(
                "Normal",
                {
                    COMPUTE_BACKEND_PREFERENCE_KEY: COMPUTE_BACKEND_CPU,
                    "cuda_generation_requested": legacy,
                },
                "tpms",
            )
            self.assertIsNone(selection.backend)
            self.assertEqual(0, cuda.warmup_calls)

        # A stale false flag must not suppress centrally selected acceleration.
        for legacy in (False, True):
            cuda = _BackendStub("cuda", "CUDA", True)
            selection = FieldComputeBackendSelector((cuda,)).select(
                "Normal", {"cuda_generation_requested": legacy}, "tpms"
            )
            self.assertIs(cuda, selection.backend)
            self.assertEqual(1, cuda.warmup_calls)

    def test_mixed_fusion_backend_is_recognized_as_accelerated(self) -> None:
        self.assertTrue(
            is_accelerated_compute_backend(
                "CUDA field + CPU merge/mesh + CPU",
            )
        )


if __name__ == "__main__":
    unittest.main()
