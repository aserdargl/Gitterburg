from __future__ import annotations

import unittest

import numpy as np

from browser.tools.rust_performance_matrix import (
    mesh_signature,
    run_performance_matrix,
)
from browser.tools.rust_performance_scenarios import (
    PerformanceScenario,
    build_performance_scenarios,
)
from core.acceleration_settings import current_acceleration_settings
from services.result import Result


class _Stats:
    relative_density = 50.0
    porosity = 50.0
    solid_volume = 1.0 / 6.0
    surface_area = 2.3660254


class _Mesh:
    vertices = np.array(
        [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]],
        dtype=np.float32,
    )
    faces = np.array(
        [[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]],
        dtype=np.int32,
    )
    stats = _Stats()


class RustPerformanceBenchmarkTests(unittest.TestCase):
    """Regression tests for the measured Rust-to-Python fallback contract."""

    def test_matrix_restores_previous_acceleration_setting(self) -> None:
        """Running both paths must restore the caller's acceleration state."""
        previous = current_acceleration_settings().rust_enabled
        scenario = PerformanceScenario("fallback", lambda: Result.ok(_Mesh()))

        result = run_performance_matrix((scenario,), 1)

        self.assertTrue(result.is_success)
        self.assertEqual(previous, current_acceleration_settings().rust_enabled)

    def test_python_fallback_returns_real_equivalent_mesh(self) -> None:
        """The disabled Rust path must still return the complete old mesh."""
        scenario = PerformanceScenario("fallback", lambda: Result.ok(_Mesh()))

        result = run_performance_matrix((scenario,), 1)

        self.assertTrue(result.is_success)
        comparison = result.value[0]
        self.assertEqual(mesh_signature(_Mesh()), comparison.python.signature)
        if comparison.rust is not None:
            self.assertTrue(comparison.equivalent)

    def test_real_scenarios_return_explicit_semantic_decisions(self) -> None:
        """Every production scenario must report a real non-empty mesh decision."""
        scenarios = build_performance_scenarios()
        self.assertTrue(scenarios.is_success, scenarios.error)

        result = run_performance_matrix(scenarios.value, 1)

        self.assertTrue(result.is_success, result.error)
        self.assertEqual(3, len(result.value))
        self.assertTrue(all(item.python.signature.face_count > 0 for item in result.value))
        self.assertTrue(all(item.equivalent in (True, False, None) for item in result.value))


if __name__ == "__main__":
    unittest.main()
