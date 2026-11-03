from __future__ import annotations

import unittest

import numpy as np

from services.advanced_porous_spinodal import SpinodalDependencies, generate_spinodal_cahn_hilliard_field
from services.advanced_porous_spinodal_solver import (
    CahnHilliardSolverSettings,
    cahn_hilliard_free_energy,
    periodic_lengths_for_endpoint_grid,
    simulate_cahn_hilliard,
)
from services.model_value_validator import validate_model_values
from services.model_service_fields import GenerationCancelledError
from services.advanced_porous_generators import get_advanced_porous_generator
from services.advanced_porous_connectivity_constants import (
    BUILD_DIRECTION_KEY,
    CONNECTIVITY_METHOD_KEY,
)


class AdvancedPorousSpinodalTests(unittest.TestCase):
    """Regression tests for the extracted Spinodal / Cahn-Hilliard service."""

    def test_generator_delegates_spinodal_field_generation(self) -> None:
        from unittest.mock import patch
        import services.advanced_porous_generators as module
        field = generate_spinodal_cahn_hilliard_field(_values(), False, 5, _dependencies())
        generator = get_advanced_porous_generator("Spinodal / Cahn-Hilliard")
        with patch.object(module, "generate_spinodal_cahn_hilliard_field", return_value=field) as generate:
            with patch.object(module, "_printable_spinodal_field", return_value=field):
                with patch.object(module, "_build_model_from_binary", return_value="model"):
                    self.assertEqual("model", generator.generate(_valid_model_values()))
        self.assertEqual(_valid_model_values(), generate.call_args.args[0])
        self.assertFalse(generate.call_args.args[1])

    def test_service_returns_binary_field_payload(self) -> None:
        """Field service must return the payload needed by the mesh builder."""
        result = generate_spinodal_cahn_hilliard_field(_values(), False, 5, _dependencies())

        self.assertEqual((5, 5, 5), result.binary.shape)
        self.assertEqual(np.bool_, result.binary.dtype)
        self.assertEqual("Phase Field", result.visualization_label)
        self.assertIn("iter=6", result.description)
        self.assertEqual(result.profile["field"], result.profile["total"])

    def test_solver_preserves_mass_without_clipping(self) -> None:
        """Periodic CH evolution must conserve the phase-field mean."""
        initial, final = _simulation_fields()

        self.assertAlmostEqual(float(np.mean(initial)), float(np.mean(final)), places=12)
        self.assertTrue(np.isfinite(final).all())
        self.assertLess(float(np.max(np.abs(final))), 1.0)

    def test_solver_dissipates_free_energy(self) -> None:
        """Default CH steps must not increase Ginzburg-Landau free energy."""
        initial, final = _simulation_fields()
        initial_energy = cahn_hilliard_free_energy(initial, _lengths(), 1.0)
        final_energy = cahn_hilliard_free_energy(final, _lengths(), 1.0)

        self.assertLess(final_energy, initial_energy)

    def test_removed_explicit_clipping_path_does_not_return(self) -> None:
        from unittest.mock import patch
        import services.advanced_porous_spinodal as module
        with patch.object(module.DEFAULT_CAHN_HILLIARD_COMPUTE_SERVICE, "simulate", wraps=module.DEFAULT_CAHN_HILLIARD_COMPUTE_SERVICE.simulate) as solve:
            result = generate_spinodal_cahn_hilliard_field(_values(), False, 5, _dependencies())
        self.assertEqual(1, solve.call_count)
        self.assertEqual((5, 5, 5), result.binary.shape)

    def test_description_identifies_periodic_mass_conserving_solver(self) -> None:
        """Generated metadata must describe the actual numerical boundary model."""
        result = generate_spinodal_cahn_hilliard_field(_values(), False, 5, _dependencies())

        self.assertIn("Mass-conserving periodic Cahn-Hilliard", result.description)

    def test_spinodal_density_replaces_legacy_threshold_control(self) -> None:
        """Spinodal output must use shared density and ignore saved threshold values."""
        low_threshold = generate_spinodal_cahn_hilliard_field({**_values(), "threshold": -99.0}, False, 8, _dependencies())
        high_threshold = generate_spinodal_cahn_hilliard_field({**_values(), "threshold": 99.0}, False, 8, _dependencies())

        self.assertTrue(np.array_equal(low_threshold.binary, high_threshold.binary))
        self.assertAlmostEqual(0.30, float(np.mean(low_threshold.binary)), places=2)

    def test_periodic_length_matches_endpoint_grid_spacing(self) -> None:
        """Spectral spacing must match the endpoint-inclusive geometry grid."""
        periodic = periodic_lengths_for_endpoint_grid((5, 9, 17), (2.0, 4.0, 8.0))

        self.assertEqual((2.5, 4.5, 8.5), periodic)

    def test_validator_rejects_non_finite_solver_values(self) -> None:
        """Non-finite CH parameters must not reach the spectral solver."""
        values = _valid_model_values()
        values["time_step"] = float("nan")

        with self.assertRaisesRegex(ValueError, "finite numbers"):
            validate_model_values("Spinodal / Cahn-Hilliard", values)

    def test_stable_defaults_replace_legacy_explicit_defaults(self) -> None:
        """UI defaults must provide enough stable evolution for phase separation."""
        generator = get_advanced_porous_generator("Spinodal / Cahn-Hilliard")
        defaults = {parameter.key: parameter.default for parameter in generator.parameter_definitions()}

        self.assertEqual(1.0, defaults["time_step"])
        self.assertEqual(200, defaults["iteration_count"])
        self.assertEqual(0.5, defaults["epsilon"])
        self.assertEqual("Bridge Islands", defaults[CONNECTIVITY_METHOD_KEY])
        self.assertEqual("Z+", defaults[BUILD_DIRECTION_KEY])
        self.assertNotIn("threshold", defaults)

    def test_preview_caps_grid_and_iterations(self) -> None:
        """Live preview must not execute the full requested CH workload."""
        generator = get_advanced_porous_generator("Spinodal / Cahn-Hilliard")
        values = {**_valid_model_values(), "grid_size": 50, "iteration_count": 200, "_preview": True}

        model = generator.generate(values)

        self.assertEqual((22, 22, 22), model.grid_shape)
        self.assertIn("iter=40", model.description)

    def test_generator_reports_solver_and_connectivity_progress(self) -> None:
        """Long full runs must expose changing sub-stages instead of appearing frozen."""
        stages: list[str] = []
        generator = get_advanced_porous_generator("Spinodal / Cahn-Hilliard")

        generator.generate({**_valid_model_values(), "grid_size": 8}, lambda: False, stages.append)

        self.assertTrue(any("Cahn-Hilliard iteration" in stage for stage in stages))
        self.assertEqual("Spinodal print connectivity", stages[-1])

    def test_generator_honors_cancellation_during_solver(self) -> None:
        """Stop requests must interrupt the CH loop before connectivity work."""
        generator = get_advanced_porous_generator("Spinodal / Cahn-Hilliard")

        with self.assertRaisesRegex(GenerationCancelledError, "stopped by user"):
            generator.generate({**_valid_model_values(), "grid_size": 8}, lambda: True)

    def test_solver_scale_is_independent_from_physical_sample_size(self) -> None:
        """Uniformly scaling the sample must not change its voxel-space CH topology."""
        small = generate_spinodal_cahn_hilliard_field(_values(), False, 8, _dependencies())
        large_values = {**_values(), "length": 10.0, "width": 10.0, "height": 10.0}
        large = generate_spinodal_cahn_hilliard_field(large_values, False, 8, _dependencies())

        self.assertTrue(np.array_equal(small.binary, large.binary))

    def test_solver_stabilizes_large_initial_noise(self) -> None:
        """Adaptive stabilization must prevent high-noise overflow."""
        rng = np.random.default_rng(7)
        initial = 5.0 * rng.standard_normal((12, 12, 12)) - 0.4
        settings = CahnHilliardSolverSettings(1.0, 1.0, 1.0, 2.0)
        final, _snapshot = simulate_cahn_hilliard(initial, _lengths(), settings, 30, 15)

        self.assertTrue(np.isfinite(final).all())
        self.assertAlmostEqual(float(np.mean(initial)), float(np.mean(final)), places=12)

    def test_validator_rejects_parameters_without_spinodal_mode(self) -> None:
        """A sample with no unstable wavelength must not claim spinodal output."""
        values = _valid_model_values()
        values["epsilon"] = 2.0

        with self.assertRaisesRegex(ValueError, "unstable spinodal mode"):
            validate_model_values("Spinodal / Cahn-Hilliard", values)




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
        "density": 30.0,
    }


def _dependencies() -> SpinodalDependencies:
    return SpinodalDependencies(
        scaled_shape=lambda *_: (5, 5, 5),
        real_coordinate_grids=_real_coordinate_grids,
        boundary_mask=_full_mask,
        binary_from_volume_fraction=_binary_from_volume_fraction,
    )


def _simulation_fields() -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(42)
    initial = 0.05 * rng.standard_normal((18, 18, 18))
    initial = initial - float(np.mean(initial)) - 0.4
    settings = CahnHilliardSolverSettings(1.0, 1.0, 1.0, 2.0)
    final, _snapshot = simulate_cahn_hilliard(initial, _lengths(), settings, 200, 100)
    return initial, final


def _lengths() -> tuple[float, float, float]:
    return (10.0, 10.0, 10.0)


def _valid_model_values() -> dict[str, float | str]:
    return {
        **_values(),
        "density": 30.0,
        "mesh": 0.1,
        "boundary": "Cuboid",
    }


def _real_coordinate_grids(shape: tuple[int, int, int], lengths: tuple[float, float, float]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    x = np.linspace(0.0, lengths[0], shape[0], dtype=np.float32)
    y = np.linspace(0.0, lengths[1], shape[1], dtype=np.float32)
    z = np.linspace(0.0, lengths[2], shape[2], dtype=np.float32)
    return np.meshgrid(x, y, z, indexing="ij")


def _full_mask(real_x: np.ndarray, *_: object) -> np.ndarray:
    return np.ones(real_x.shape, dtype=bool)


def _binary_from_volume_fraction(
    field: np.ndarray,
    mask: np.ndarray,
    volume_fraction: float,
) -> tuple[np.ndarray, float]:
    threshold = float(np.quantile(field[mask], 1.0 - volume_fraction))
    return (field >= threshold) & mask, threshold


if __name__ == "__main__":
    unittest.main()

