"""Shared options and validation tolerances for STEP geometry exchange."""

STEP_OPTIONS_FILE = "options.json"
STEP_REPORT_FILE = "report.json"
STEP_ALLOW_OPEN_KEY = "allow_open"
STEP_REQUIRE_NATIVE_KEY = "require_native"
STEP_VALIDATION_RELATIVE_TOLERANCE = 1.0e-5
STEP_VALIDATION_ABSOLUTE_TOLERANCE = 1.0e-7
STEP_INTEGRAL_ABSOLUTE_TOLERANCE = 0.0
STEP_STAGE_READING = "STEP: reopening and checking exported geometry"
STEP_SURFACE_NOTICE = "Faceted STEP: {solids} solids, {shells} shells, {faces} faces; {open_components} open components."
STEP_ARRAY_ERROR = "STEP requires finite vertices and valid non-degenerate triangle indices."
STEP_EMPTY_ERROR = "No surface geometry is available for STEP export."
STEP_MESH_CONSTRUCTION_SCALE = 1.0e6
STEP_INDEXED_BUILD_ERROR = "STEP could not build shared CAD topology from the triangle mesh."
STEP_NONMANIFOLD_ERROR = "STEP input has {count} non-manifold edges shared by more than two faces. Example edge vertex coordinates: {coordinates}. A valid solid boundary is required; proximity welding or dropping nonzero faces would change the geometry."
