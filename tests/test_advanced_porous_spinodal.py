from __future__ import annotations

from pathlib import Path
import unittest

import numpy as np

from services.advanced_porous_spinodal import SpinodalDependencies, generate_spinodal_cahn_hilliard_field


class AdvancedPorousSpinodalTests(unittest.TestCase):
    """Regression tests for the extracted Spinodal / Cahn-Hilliard service."""

    def test_generator_delegates_spinodal_field_generation(self) -> None:
        """Generator must not own the Cahn-Hilliard simulation loop."""
        section = _spinodal_generator_source()

        self.assertIn("generate_spinodal_cahn_hilliard_field(", section)
        self.assertNotIn("chemical_potential", section)
        self.assertNotIn("def laplacian", section)
        self.assertNotIn("np.roll(arr, 1, 0)", section)

    def test_service_returns_binary_field_payload(self) -> None:
        """Field service must return the payload needed by the mesh builder."""
        result = generate_spinodal_cahn_hilliard_field(_values(), False, 5, _dependencies())

        self.assertEqual((5, 5, 5), result.binary.shape)
        self.assertEqual(np.bool_, result.binary.dtype)
        self.assertEqual("Phase Field", result.visualization_label)
        self.assertIn("iter=6", result.description)
        self.assertEqual(result.profile["field"], result.profile["total"])


def _spinodal_generator_source() -> str:
    source = Path("services/advanced_porous_generators.py").read_text(encoding="utf-8")
    return source.split("class SpinodalCahnHilliardGenerator", 1)[1].split("ADVANCED_POROUS_GENERATORS", 1)[0]


def _values() -> dict[str, float]:
    return {
        "length": 2.0,
        "width": 2.0,
        "height": 2.0,
        "initial_noise": 0.02,
        "mobility": 1.0,
        "epsilon": 1.0,
        "time_step": 0.08,
        "iteration_count": 6,
        "random_seed": 13,
        "threshold": 0.0,
    }


def _dependencies() -> SpinodalDependencies:
    return SpinodalDependencies(
        scaled_shape=lambda *_: (5, 5, 5),
        real_coordinate_grids=_real_coordinate_grids,
        boundary_mask=_full_mask,
        normalize_field=_normalize_field,
        binary_from_threshold=_binary_from_threshold,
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

