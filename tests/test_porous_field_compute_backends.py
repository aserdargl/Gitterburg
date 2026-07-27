from __future__ import annotations

import unittest

import numpy as np

from core.porous import stochastic_foam_field, voronoi_distance_field
from services.cuda_porous_field_backend import CudaPorousFieldBackend
from services.opencl_porous_field_backend import OpenClPorousFieldBackend
from services.porous_field_request import PorousFieldRequest


class PorousFieldComputeBackendsTest(unittest.TestCase):
    """Protect standard porous field parity across GPU backends."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.backends = (
            CudaPorousFieldBackend(), OpenClPorousFieldBackend(),
        )
        if not all(backend.warmup().is_success for backend in cls.backends):
            raise unittest.SkipTest("CUDA and OpenCL porous backends are required.")

    def test_voronoi_matches_cpu_field(self) -> None:
        coordinates = _coordinates()
        request = PorousFieldRequest(
            "Voronoi Cell", _values(), coordinates[0].shape,
            coordinates, (4.0, 5.0, 6.0),
        )
        expected = voronoi_distance_field(
            *coordinates, request.lengths, 12, 17,
        )
        for backend in self.backends:
            with self.subTest(backend=backend.identifier):
                result = backend.evaluate(request)
                self.assertTrue(result.is_success, result.error)
                np.testing.assert_allclose(
                    result.value, expected, rtol=3e-6, atol=3e-6,
                )

    def test_stochastic_foam_preserves_cpu_statistics(self) -> None:
        shape = (17, 15, 13)
        request = PorousFieldRequest("Stochastic Foam", _values(), shape)
        expected = stochastic_foam_field(shape, 1.6, 17)
        for backend in self.backends:
            with self.subTest(backend=backend.identifier):
                result = backend.evaluate(request)
                self.assertTrue(result.is_success, result.error)
                self.assertAlmostEqual(float(np.mean(result.value)), 0.0, places=5)
                self.assertAlmostEqual(float(np.std(result.value)), 1.0, places=5)
                correlation = np.corrcoef(
                    expected.reshape(-1), result.value.reshape(-1),
                )[0, 1]
                self.assertGreater(correlation, 0.99999)


def _coordinates():
    axes = (
        np.linspace(0.0, 4.0, 11, dtype=np.float32),
        np.linspace(0.0, 5.0, 9, dtype=np.float32),
        np.linspace(0.0, 6.0, 7, dtype=np.float32),
    )
    return np.meshgrid(*axes, indexing="ij")


def _values() -> dict[str, object]:
    return {
        "seed_count": 12,
        "random_seed": 17,
        "foam_sigma": 1.6,
    }


if __name__ == "__main__":
    unittest.main()

