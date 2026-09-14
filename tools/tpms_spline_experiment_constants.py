"""Settings for the isolated Schwarz P surface-fitting experiment."""

from pathlib import Path
from math import pi

OUTPUT_DIRECTORY = Path(__file__).resolve().parents[1] / "artifacts" / "tpms_spline_experiment"
CELL_SIZE_MM = 2.0
PHASE_CENTER = pi / 2
PHASE_HALF_WIDTH = 0.35
GRID_SIZES = (7, 11, 17)
VALIDATION_GRID_SIZE = 30
SAMPLED_ERROR_LIMIT_MM = 0.001
CAD_FACE_TOLERANCE_MM = 1.0e-7
