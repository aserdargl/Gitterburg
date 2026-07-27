from __future__ import annotations

import unittest

import numpy as np

from services.advanced_porous_spinodal_solver import (
    CahnHilliardSolverSettings,
    simulate_cahn_hilliard,
)
from services.cuda_cahn_hilliard_backend import CudaCahnHilliardBackend
from services.cahn_hilliard_compute_request import CahnHilliardComputeRequest


class CudaCahnHilliardBackendTest(unittest.TestCase):
    """Protect CUDA FFT equivalence for the Spinodal solver."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.backend = CudaCahnHilliardBackend()
        if not cls.backend.warmup().is_success:
            raise unittest.SkipTest("CUDA FFT backend is unavailable.")

    def test_cuda_solver_matches_cpu_and_preserves_mass(self) -> None:
        rng = np.random.default_rng(9)
        initial = rng.standard_normal((10, 9, 8)) * 0.03 - 0.4
        settings = CahnHilliardSolverSettings(1.0, 0.5, 0.4, 2.0)
        cpu, cpu_snapshot = simulate_cahn_hilliard(
            initial, (10.0, 9.0, 8.0), settings, 12, 6,
        )
        request = CahnHilliardComputeRequest(
            initial, (10.0, 9.0, 8.0), settings, 12, 6, "cuda",
        )
        result = self.backend.simulate(request)
        self.assertTrue(result.is_success, result.error)
        cuda, cuda_snapshot = result.value
        np.testing.assert_allclose(cuda, cpu, rtol=2e-11, atol=2e-11)
        np.testing.assert_allclose(
            cuda_snapshot, cpu_snapshot, rtol=2e-11, atol=2e-11,
        )
        self.assertAlmostEqual(float(np.mean(cuda)), float(np.mean(initial)), places=12)


if __name__ == "__main__":
    unittest.main()
