from __future__ import annotations

from pathlib import Path
import unittest

import numpy as np

from services.advanced_porous_wang_tile import WangTileDependencies, generate_wang_tile_field


class AdvancedPorousWangTileTests(unittest.TestCase):
    """Regression tests for the extracted Wang tile field service."""

    def test_generator_delegates_wang_tile_field_generation(self) -> None:
        """Generator must not own tile placement and volume assembly loops."""
        section = _wang_tile_generator_source()

        self.assertIn("generate_wang_tile_field(", section)
        self.assertNotIn("_build_wang_tile_library", section)
        self.assertNotIn("placed[ix][iy][iz]", section)
        self.assertNotIn("volume[xs, ys, zs]", section)

    def test_service_returns_binary_field_payload(self) -> None:
        """Field service must return the payload needed by the mesh builder."""
        result = generate_wang_tile_field(_values(), False, _dependencies())

        self.assertEqual((6, 6, 6), result.binary.shape)
        self.assertEqual(np.bool_, result.binary.dtype)
        self.assertEqual("Tile Occupancy Field", result.visualization_label)
        self.assertIn("tile=3", result.description)
        self.assertIn("grid=2^3", result.description)
        self.assertEqual(result.profile["field"], result.profile["total"])


def _wang_tile_generator_source() -> str:
    source = Path("services/advanced_porous_generators.py").read_text(encoding="utf-8")
    return source.split("class WangTileGenerator", 1)[1].split("def _wang_tile_dependencies", 1)[0]


def _values() -> dict[str, float]:
    return {
        "length": 2.0,
        "width": 2.0,
        "height": 2.0,
        "tile_size": 3,
        "grid_tile_count": 2,
        "random_seed": 5,
        "density": 35.0,
        "porosity_bias": 0.0,
    }


def _dependencies() -> WangTileDependencies:
    return WangTileDependencies(
        int6=_int6,
        real_coordinate_grids=_real_coordinate_grids,
        boundary_mask=_full_mask,
        normalize_field=_normalize_field,
        binary_from_volume_fraction=_binary_from_volume_fraction,
        smooth_field=lambda field, _sigma, _mode: field,
    )


def _int6(values: object) -> tuple[int, int, int, int, int, int]:
    array = np.asarray(values, dtype=int).reshape(-1)
    return tuple(int(array[index]) for index in range(6))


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


def _binary_from_volume_fraction(field: np.ndarray, mask: np.ndarray, density: float) -> tuple[np.ndarray, float]:
    threshold = float(np.quantile(field[mask], 1.0 - density))
    return (field >= threshold) & mask, threshold


if __name__ == "__main__":
    unittest.main()

