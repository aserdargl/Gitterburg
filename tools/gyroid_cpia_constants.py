"""Constants for the isolated Gyroid constrained-PIA experiment."""

from pathlib import Path


OUTPUT_DIRECTORY = Path(__file__).resolve().parents[1] / "artifacts" / "gyroid_cpia_experiment"
CELL_SIZE_MM = 2.0
PHASE_HALF_WIDTH = 0.55
CONTROL_POINT_COUNT = 17
VALIDATION_GRID_SIZE = 33
SPLINE_DEGREE = 3
MAX_ITERATIONS = 4000
CONSTRAINED_PIA_RELAXATION = 0.1
FIT_TOLERANCE_MM = 1.0e-10
SAMPLED_ERROR_LIMIT_MM = 1.0e-4
CAD_FACE_TOLERANCE_MM = 1.0e-7
