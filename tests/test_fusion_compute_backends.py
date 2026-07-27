from __future__ import annotations

import unittest
from unittest.mock import patch

import numpy as np

from core.libraries import tpms_library
from services.compute_backend_constants import (
    COMPUTE_BACKEND_CPU,
    COMPUTE_BACKEND_CUDA,
    COMPUTE_BACKEND_OPENCL,
    FUSION_CUDA_COMPUTE_BACKEND,
    FUSION_OPENCL_COMPUTE_BACKEND,
)
from services.model_field_evaluator import (
    FieldEvaluationInput,
    evaluate_model_field,
)
from services.result import Result


class FusionComputeBackendsTest(unittest.TestCase):
    """Protect exact Fusion component acceleration and CPU fallback."""

    def test_cuda_and_opencl_match_cpu_fusion_fields(self) -> None:
        cpu = evaluate_model_field(_input(COMPUTE_BACKEND_CPU))
        for backend in (COMPUTE_BACKEND_CUDA, COMPUTE_BACKEND_OPENCL):
            result = evaluate_model_field(_input(backend))
            np.testing.assert_allclose(
                result.field_values, cpu.field_values, rtol=3e-6, atol=3e-6,
            )
            np.testing.assert_allclose(
                result.signed_field_override,
                cpu.signed_field_override,
                rtol=3e-6,
                atol=3e-6,
            )
            self.assertEqual(
                np.count_nonzero(result.signed_field_override <= 0.0),
                np.count_nonzero(cpu.signed_field_override <= 0.0),
            )
        self.assertEqual(FUSION_CUDA_COMPUTE_BACKEND, evaluate_model_field(
            _input(COMPUTE_BACKEND_CUDA),
        ).backend)
        self.assertEqual(FUSION_OPENCL_COMPUTE_BACKEND, evaluate_model_field(
            _input(COMPUTE_BACKEND_OPENCL),
        ).backend)

    def test_explicit_cpu_cannot_return_to_accelerated_fusion_path(self) -> None:
        result = evaluate_model_field(_input(COMPUTE_BACKEND_CPU))

        self.assertEqual("CPU", result.backend)

    def test_accelerator_failure_preserves_exact_cpu_fallback(self) -> None:
        cpu = evaluate_model_field(_input(COMPUTE_BACKEND_CPU))
        with patch(
            "services.model_service_fields."
            "DEFAULT_FUSION_FIELD_COMPUTE_SERVICE.evaluate",
            return_value=Result.fail("backend failed"),
        ):
            result = evaluate_model_field(_input(COMPUTE_BACKEND_CUDA))

        self.assertEqual("CPU", result.backend)
        np.testing.assert_array_equal(cpu.field_values, result.field_values)


def _input(backend: str) -> FieldEvaluationInput:
    axis = np.linspace(0.0, 2.0 * np.pi, 18, dtype=np.float32)
    phase = np.meshgrid(axis, axis, axis, indexing="ij")
    real_axis = np.linspace(0.0, 6.0, 18, dtype=np.float32)
    real = np.meshgrid(real_axis, real_axis, real_axis, indexing="ij")
    values = {
        "tpms": "Gyroid",
        "compute_backend": backend,
        "fusion_axis": "Z",
        "structures": (_structure("Gyroid"), _structure("Neovius")),
        "merge_regions": ({"method": "smoothstep", "blend_width": 0.18},),
    }
    return FieldEvaluationInput(
        "Fusion", values, "tpms", tpms_library,
        *phase, *real, *real, [6.0, 6.0, 6.0],
        np.ones(phase[0].shape, dtype=bool),
    )


def _structure(name: str) -> dict[str, object]:
    return {
        "name": name,
        "tpms": name,
        "family": "tpms",
        "density": 30.0,
        "tpms_morphology": "Solid",
        "tpms_solid_phase": "Phase A",
    }


if __name__ == "__main__":
    unittest.main()
