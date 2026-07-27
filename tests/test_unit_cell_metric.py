import unittest

import numpy as np

from services.unit_cell_metric import (
    UNIT_CELL_B_OVER_A_KEY,
    UNIT_CELL_C_OVER_A_KEY,
    UNIT_CELL_ORTHORHOMBIC,
    UNIT_CELL_SYSTEM_KEY,
    UNIT_CELL_TETRAGONAL,
    transform_lattice_phase_coordinates,
)


class UnitCellMetricTest(unittest.TestCase):
    def test_cubic_metric_preserves_phase_coordinates(self) -> None:
        grid = np.array([1.0, 2.0])
        result = transform_lattice_phase_coordinates({}, grid, grid, grid)
        self.assertTrue(all(np.array_equal(axis, grid) for axis in result))

    def test_tetragonal_metric_changes_only_c_phase(self) -> None:
        grid = np.array([2.0])
        values = {UNIT_CELL_SYSTEM_KEY: UNIT_CELL_TETRAGONAL, UNIT_CELL_C_OVER_A_KEY: 2.0}
        result = transform_lattice_phase_coordinates(values, grid, grid, grid)
        self.assertEqual((2.0, 2.0, 1.0), tuple(axis[0] for axis in result))

    def test_orthorhombic_metric_changes_b_and_c_phases(self) -> None:
        grid = np.array([6.0])
        values = {UNIT_CELL_SYSTEM_KEY: UNIT_CELL_ORTHORHOMBIC, UNIT_CELL_B_OVER_A_KEY: 2.0, UNIT_CELL_C_OVER_A_KEY: 3.0}
        result = transform_lattice_phase_coordinates(values, grid, grid, grid)
        self.assertEqual((6.0, 3.0, 2.0), tuple(axis[0] for axis in result))


if __name__ == "__main__":
    unittest.main()
