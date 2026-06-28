from __future__ import annotations

import unittest

from services.wall_parameter_solver import (
    CELL,
    COUNT,
    DENSITY,
    THICKNESS,
    build_calibration,
    solve,
)


class WallParameterCalibrationTest(unittest.TestCase):
    """The density↔thickness calibration must be monotonic and invertible."""

    def setUp(self) -> None:
        self.calib = build_calibration("tpms", "Gyroid")

    def test_calibration_table_is_monotonic(self) -> None:
        table = self.calib.thickness_per_cell
        self.assertTrue((table[1:] >= table[:-1]).all())

    def test_density_thickness_round_trip(self) -> None:
        # Thin walls below ~15 % density approach the calibration grid resolution,
        # so the geometric thickness measurement is only reliable mid-range.
        for density in (25.0, 40.0, 55.0, 75.0):
            thickness = self.calib.density_to_thickness(density, cell=4.0)
            recovered = self.calib.thickness_to_density(thickness, cell=4.0)
            self.assertAlmostEqual(density, recovered, delta=3.0)

    def test_thickness_never_exceeds_cell(self) -> None:
        for density in (30.0, 50.0, 70.0, 90.0):
            self.assertLess(self.calib.density_to_thickness(density, cell=5.0), 5.0)

    def test_thickness_scales_linearly_with_cell(self) -> None:
        t1 = self.calib.density_to_thickness(30.0, cell=1.0)
        t2 = self.calib.density_to_thickness(30.0, cell=2.0)
        self.assertAlmostEqual(t2, 2.0 * t1, delta=1e-6)


class WallParameterSolveTest(unittest.TestCase):
    """Lock-aware solve must respect locked and freshly edited parameters."""

    def setUp(self) -> None:
        self.calib = build_calibration("tpms", "Gyroid")

    def _values(self) -> dict[str, float]:
        return {DENSITY: 30.0, THICKNESS: 1.0, CELL: 4.0, COUNT: 1.0}

    def test_editing_density_updates_thickness(self) -> None:
        result = solve(self.calib, self._values(), {THICKNESS: False, DENSITY: False, CELL: False}, DENSITY)
        self.assertIn(THICKNESS, result.changes)
        self.assertNotIn(DENSITY, result.changes)
        self.assertFalse(result.conflict)

    def test_editing_thickness_with_locked_density_updates_cell(self) -> None:
        result = solve(self.calib, self._values(), {DENSITY: True, CELL: False}, THICKNESS)
        self.assertIn(CELL, result.changes)
        self.assertNotIn(DENSITY, result.changes)

    def test_all_locked_reports_conflict(self) -> None:
        result = solve(self.calib, self._values(), {DENSITY: True, THICKNESS: True, CELL: True}, DENSITY)
        self.assertTrue(result.conflict)
        self.assertEqual(result.changes, {})

    def test_c2_shrinks_thickness_when_span_exceeds_available(self) -> None:
        values = {DENSITY: 30.0, THICKNESS: 5.0, CELL: 4.0, COUNT: 4.0}
        result = solve(self.calib, values, {THICKNESS: False, COUNT: True}, COUNT, available_span=10.0)
        self.assertIn(THICKNESS, result.changes)
        self.assertLessEqual((2 * 4 - 1) * result.changes[THICKNESS], 10.0 + 1e-6)


if __name__ == "__main__":
    unittest.main()
