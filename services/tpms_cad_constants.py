"""Limits and labels for the first equation-driven TPMS CAD route."""

from constants import SCHWARZ_PRIMITIVE_NAME

TPMS_CAD_STRUCTURE = SCHWARZ_PRIMITIVE_NAME
TPMS_CAD_MORPHOLOGY = "Solid"
TPMS_CAD_DENSITY_PERCENT = 50.0
TPMS_CAD_DENSITY_TOLERANCE = 1.0e-9
TPMS_CAD_BOUNDARY = "Cuboid"
TPMS_CAD_GRID_SIZE = 17
TPMS_CAD_VALIDATION_SIZE = 31
TPMS_CAD_MAX_CELLS = 27
TPMS_CAD_FACE_TOLERANCE_SCALE = 5.0e-8
TPMS_CAD_SEWING_TOLERANCE_SCALE = 5.0e-7
TPMS_CAD_MINIMUM_KERNEL_TOLERANCE_MM = 1.0e-9
TPMS_CAD_EXPECTED_PATCHES = 48
TPMS_CAD_EXPECTED_BOUNDARY_LOOPS = 6
TPMS_CAD_HEXAGON_VERTICES = (
    (1, 0, -1), (1, -1, 0), (0, -1, 1),
    (-1, 0, 1), (-1, 1, 0), (0, 1, -1),
)
TPMS_CAD_STAGES = (
    "CAD: fitting equation surfaces",
    "CAD: sewing TPMS patches",
    "CAD: repeating TPMS cells",
    "CAD: clipping TPMS boundary",
)
TPMS_CAD_CELL_LIMIT_NOTICE = "Native TPMS CAD currently supports up to 27 repeated cells."
TPMS_CAD_TOLERANCE_NOTICE = "Native TPMS CAD could not satisfy the requested sampled surface deviation."
TPMS_CAD_BUILD_NOTICE = "Native TPMS CAD construction failed: {error}"
TPMS_CAD_DESCRIPTION = "Equation-driven S. Primitive B-spline solid; display mesh is tessellated afterward"

