"""Independent full-cell experiment settings; physical dimensions are millimetres."""

from pathlib import Path

OUTPUT_DIRECTORY = Path(__file__).resolve().parents[1] / "artifacts" / "tpms_cell_experiment"
CELL_SIZE_MM = 2.0
GRID_SIZE = 17
SEWING_TOLERANCE_MM = 1.0e-6
FACE_TOLERANCE_MM = 1.0e-7
SAMPLED_ERROR_LIMIT_MM = 0.001
VALIDATION_SIZE = 40
REFERENCE_GRID_SIZE = 81
EXPECTED_BOUNDARY_LOOPS = 6
EXPECTED_PATCH_COUNT = 48
VOLUME_RELATIVE_TOLERANCE = 1.0e-5
BOUNDARY_CHECK_SAMPLES = 9
HEXAGON_VERTICES = ((1, 0, -1), (1, -1, 0), (0, -1, 1),
                    (-1, 0, 1), (-1, 1, 0), (0, 1, -1))

