from __future__ import annotations

from pathlib import Path
import unittest

import numpy as np

from services.advanced_porous_gaussian_random_field import (
    GaussianRandomFieldDependencies,
    generate_gaussian_random_field,
)


class AdvancedPorousGaussianRandomFieldTests(unittest.TestCase):
    """Regression tests for the extracted Gaussian random-field service."""

    def test_generator_delegates_gaussian_random_field_generation(self) -> None:
        """Generator must not own the Gaussian random-field construction."""
        section = _gaussian_generator_source()

        self.assertIn("generate_gaussian_random_field(", section)
        self.assertNotIn("rng.standard_normal", section)
        self.assertNotIn("values.get(\"correlation_length\"", section)
        self.assertNotIn("gaussian_filter", section)

    def test_service_returns_binary_field_payload(self) -> None:
        """Field service must return the payload needed by the mesh builder."""
        result = generate_gaussian_random_field(_values(), 5, _dependencies())

        self.assertEqual((5, 5, 5), result.binary.shape)
        self.assertEqual(np.bool_, result.binary.dtype)
        self.assertEqual("GRF Field", result.visualization_label)
        self.assertEqual("Gaussian random field prototype generated.", result.description)
        self.assertEqual({"field": 0.0, "total": 0.0}, result.profile)


def _gaussian_generator_source() -> str:
    source = Path("services/advanced_porous_generators.py").read_text(encoding="utf-8")
    return source.split("class GaussianRandomFieldGenerator", 1)[1].split("class ReactionDiffusionGenerator", 1)[0]


def _values() -> dict[str, float]:
    return {
        "length": 2.0,
        "width": 2.0,
        "height": 2.0,
        "random_seed": 17,
        "correlation_length": 1.0,
        "threshold": 0.0,
    }


def _dependencies() -> GaussianRandomFieldDependencies:
    return GaussianRandomFieldDependencies(
        scaled_shape=lambda *_: (5, 5, 5),
        real_coordinate_grids=_real_coordinate_grids,
        boundary_mask=_full_mask,
        normalize_field=_normalize_field,
        binary_from_threshold=_binary_from_threshold,
        smooth_field=lambda field, _sigma, _mode: field,
    )


def _real_coordinate_grids(shape: tuple[int, int, int], lengths: tuple[float, float, float]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    x = np.linspace(0.0, lengths[0], shape[0], dtype=np.float32)
    y = np.linspace(0.0, lengths[1], shape[1], dtype=np.float32)
    z = np.linspace(0.0, lengths[2], shape[2], dtype=np.float32)
    return np.meshgrid(x, y, z, indexing="ij")


def _full_mask(real_x: np.ndarray, *_: object) -> np.ndarray:
    return np.ones(real_x.shape, dtype=bool)


def _normalize_field(field: np.ndarray) -> np.ndarray:
    field = np.asarray(field, dtype=np.float32)
    field -= float(np.mean(field))
    std = float(np.std(field))
    return field / std if std > 1e-8 else field


def _binary_from_threshold(field: np.ndarray, mask: np.ndarray, threshold: float) -> np.ndarray:
    return (field >= threshold) & mask


if __name__ == "__main__":
    unittest.main()
