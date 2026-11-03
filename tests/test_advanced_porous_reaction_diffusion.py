from __future__ import annotations

import unittest

import numpy as np

from services.advanced_porous_reaction_diffusion import (
    ReactionDiffusionDependencies,
    generate_reaction_diffusion_field,
)


class AdvancedPorousReactionDiffusionTests(unittest.TestCase):
    """Regression tests for the extracted reaction-diffusion field service."""

    def test_generator_delegates_reaction_diffusion_field_generation(self) -> None:
        """Pass the service payload unchanged into the shared model builder."""
        from unittest.mock import ANY, patch
        from types import SimpleNamespace
        import services.advanced_porous_generators as generators

        values = {**_values(), "grid_size": 8, "_preview": True}
        field = SimpleNamespace(binary=object(), description="field description",
                                visualization_field=object(), visualization_label="field label",
                                profile={"field": 0.25})
        model = object()
        with patch.object(generators, "generate_reaction_diffusion_field", return_value=field) as generate, patch.object(
            generators, "_build_model_from_binary", return_value=model
        ) as build:
            generator = generators.ReactionDiffusionGenerator()
            self.assertIs(generator.generate(values), model)
        generate.assert_called_once_with(values, True, 8, ANY)
        build.assert_called_once_with(field.binary, values, generator.display_name, field.description,
                                      visualization_field=field.visualization_field,
                                      visualization_label=field.visualization_label, profile=field.profile)

    def test_service_returns_binary_field_payload(self) -> None:
        """Field service must return the payload needed by the mesh builder."""
        result = generate_reaction_diffusion_field(_values(), False, 5, _dependencies())

        self.assertEqual((5, 5, 5), result.binary.shape)
        self.assertEqual(np.bool_, result.binary.dtype)
        self.assertEqual("RD Final Field", result.visualization_label)
        self.assertIn("iter=4", result.description)
        self.assertIn("threshold=0.000", result.description)
        self.assertGreaterEqual(result.profile["field"], 0.0)
        self.assertEqual(result.profile["field"], result.profile["total"])




def _values() -> dict[str, float]:
    return {
        "length": 2.0,
        "width": 2.0,
        "height": 2.0,
        "iteration_count": 4,
        "random_seed": 7,
        "initial_noise": 0.02,
        "threshold": 0.0,
    }


def _dependencies() -> ReactionDiffusionDependencies:
    return ReactionDiffusionDependencies(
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
