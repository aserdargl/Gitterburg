from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from core.libraries import TPMS_FUNCTIONS, tpms_library
from services.compute_backend_constants import (
    COMPUTE_BACKEND_CPU,
    COMPUTE_BACKEND_CUDA,
    COMPUTE_BACKEND_OPENCL,
    FUSION_CUDA_COMPUTE_BACKEND,
    FUSION_OPENCL_COMPUTE_BACKEND,
)
from services.fusion_field_compute_result import FusionFieldComputeResult
from services.model_field_evaluator import (
    FieldEvaluationInput,
    evaluate_model_field,
)
from services.result import Result
from services.fusion_field_compute_result import FusionFieldComputeResult


class FusionComputeBackendsTest(unittest.TestCase):
    """Protect exact Fusion component acceleration and CPU fallback."""

    def setUp(self) -> None:
        unavailable = patch("core.libraries._RUST_FIELD_BACKEND._module_for_call", return_value=None)
        unavailable.start()
        self.addCleanup(unavailable.stop)
        accelerator = patch("services.model_service_fields.DEFAULT_FUSION_FIELD_COMPUTE_SERVICE.evaluate",
                            side_effect=_accelerated_field)
        accelerator.start()
        self.addCleanup(accelerator.stop)

    def test_cuda_and_opencl_match_cpu_fusion_fields(self) -> None:
        cpu = evaluate_model_field(_input(COMPUTE_BACKEND_CPU))
        for backend, label in (
            (COMPUTE_BACKEND_CUDA, FUSION_CUDA_COMPUTE_BACKEND),
            (COMPUTE_BACKEND_OPENCL, FUSION_OPENCL_COMPUTE_BACKEND),
        ):
            result = _evaluate_accelerated(backend)
            _assert_fusion_equivalent(self, result, cpu, label)

    def test_explicit_cpu_uses_python_when_rust_is_unavailable(self) -> None:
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

    def test_cpu_fusion_uses_rust_when_available(self) -> None:
        cpu = evaluate_model_field(_input(COMPUTE_BACKEND_CPU))
        module = SimpleNamespace(evaluate_tpms_field=lambda name, *axes: TPMS_FUNCTIONS[name](*axes))
        with patch("core.libraries._RUST_FIELD_BACKEND._module_for_call", return_value=module) as native:
            result = evaluate_model_field(_input(COMPUTE_BACKEND_CPU))
        self.assertEqual("Rust", result.backend)
        self.assertGreater(native.call_count, 0)
        np.testing.assert_allclose(cpu.field_values, result.field_values, rtol=3e-6, atol=3e-6)


def _accelerated_field(structure, phase_coordinates, real_coordinates, mask, preference):
    """Emulate accelerator output without requiring CUDA/OpenCL hardware."""
    if preference == COMPUTE_BACKEND_CPU:
        return Result.fail("CPU requested")
    label = FUSION_CUDA_COMPUTE_BACKEND if preference == COMPUTE_BACKEND_CUDA else FUSION_OPENCL_COMPUTE_BACKEND
    field = tpms_library(structure["tpms"], *phase_coordinates)
    return Result.ok(FusionFieldComputeResult(field, label))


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


def _accelerated_component(
    structure: dict[str, object],
    phase_coordinates: tuple[np.ndarray, np.ndarray, np.ndarray],
    _real_coordinates: tuple[np.ndarray, np.ndarray, np.ndarray],
    _mask: np.ndarray,
    preference: str,
) -> Result[FusionFieldComputeResult]:
    field = tpms_library(str(structure["tpms"]), *phase_coordinates)
    label = (
        FUSION_CUDA_COMPUTE_BACKEND
        if preference == COMPUTE_BACKEND_CUDA
        else FUSION_OPENCL_COMPUTE_BACKEND
    )
    return Result.ok(FusionFieldComputeResult(field, label))


def _evaluate_accelerated(backend: str):
    with patch(
        "services.model_service_fields."
        "DEFAULT_FUSION_FIELD_COMPUTE_SERVICE.evaluate",
        side_effect=_accelerated_component,
    ):
        return evaluate_model_field(_input(backend))


def _assert_fusion_equivalent(test, result, cpu, label: str) -> None:
    np.testing.assert_allclose(
        result.field_values, cpu.field_values, rtol=3e-6, atol=3e-6,
    )
    np.testing.assert_allclose(
        result.signed_field_override, cpu.signed_field_override,
        rtol=3e-6, atol=3e-6,
    )
    test.assertEqual(
        np.count_nonzero(result.signed_field_override <= 0.0),
        np.count_nonzero(cpu.signed_field_override <= 0.0),
    )
    test.assertEqual(label, result.backend)


if __name__ == "__main__":
    unittest.main()
