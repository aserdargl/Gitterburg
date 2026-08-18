"""Constants for direct beam-instance previews."""

BEAM_PREVIEW_MODE = "Normal"
BEAM_PREVIEW_FAMILY = "lattice"
BEAM_PREVIEW_BOUNDARY = "Cuboid"
BEAM_PREVIEW_BACKEND = "Beam instances"
BEAM_PREVIEW_DESCRIPTION_SUFFIX = "Direct beam-instance preview"
BEAM_DIRECT_BACKEND = "Beam lattice geometry"
BEAM_DIRECT_DESCRIPTION_SUFFIX = "Direct mesh-free beam lattice"
BEAM_PREVIEW_SAMPLE_POINTS = 64
BEAM_PREVIEW_MAX_SOURCE_SEGMENTS = 2_000_000
BEAM_PREVIEW_CELL_TOLERANCE = 1e-6
BEAM_PREVIEW_COORDINATE_DECIMALS = 7
BEAM_PREVIEW_CYLINDER_RESOLUTION = 12
BEAM_PREVIEW_CYLINDER_ROTATION_DEGREES = -90.0
BEAM_PREVIEW_SPHERE_PHI_RESOLUTION = 10
BEAM_PREVIEW_SPHERE_THETA_RESOLUTION = 12
BEAM_PREVIEW_DIRECTION_ARRAY = "beamDirection"
BEAM_PREVIEW_SCALE_ARRAY = "beamScale"
BEAM_PREVIEW_PROFILE_KEY = "preview_backend"
BEAM_PREVIEW_BEAM_COUNT_KEY = "preview_beam_count"
BEAM_PREVIEW_NODE_COUNT_KEY = "preview_node_count"
BEAM_PREVIEW_FULL_ROTATION = 2.0
BEAM_PREVIEW_BLOCKED_KEYS = (
    "boundary_layers_enabled",
    "center_gap_enabled",
    "core_layers_enabled",
    "custom_enabled",
    "fdm_enabled",
    "negative_geometry",
    "sandwich_enabled",
    "twist_after_generated",
    "twist_enabled",
    "wall_layers_enabled",
)
