"""Physical approximation limits and CAD parameters for shared quad conversion."""

from math import cos, radians

QUAD_MAX_DISTANCE_MM = 0.001
QUAD_PLANAR_DISTANCE_MM = 1.0e-12
QUAD_MIN_NORMAL_DOT = cos(radians(10))
QUAD_CANDIDATE_BATCH_SIZE = 32768
QUAD_DEGREE = 1
QUAD_KNOTS = (0., 1.)
QUAD_MULTIPLICITY = QUAD_DEGREE + 1
QUAD_UV_CORNERS = ((0., 0.), (1., 0.), (1., 1.), (0., 1.))
QUAD_PCURVE_TOLERANCE = 1.0e-7
QUAD_STAGE_PLANNING = "STEP: planning bounded quad surfaces"
QUAD_STAGE_FALLBACK = "STEP: retaining original triangles ({reason})"
QUAD_SURFACE_NOTICE = "Quad STEP: {solids} solids, {faces} faces; {curved_quad_faces} curved patches, {open_components} open components."
QUAD_NO_CURVES_REASON = "no curved pairs within geometry limits"
QUAD_INVALID_REASON = "quad CAD topology is invalid"
QUAD_INTEGRAL_REASON = "quad conversion changed source area, volume or bounds beyond existing validation limits"

