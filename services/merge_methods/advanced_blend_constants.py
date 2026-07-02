DISTANCE_BLEND_KEY = "gradient_normalized_distance"
DISTANCE_BLEND_DISPLAY_NAME = "Gradient-Normalized Distance Blend"
DISTANCE_BLEND_DESCRIPTION = "Blend first-order pseudo-distance fields to reduce algebraic-field distortion."
DISTANCE_BLEND_EQUATION = "d_i = s_i / max(|grad s_i|, epsilon); d = (1-w)d_1 + wd_2"
DISTANCE_BLEND_NOTE = (
    "Uses gradient-normalized signed fields as a first-order pseudo-distance approximation; "
    "it is not an exact signed-distance reinitialization or the full Rockwood displacement method."
)
WENDLAND_BLEND_KEY = "wendland_c2"
WENDLAND_BLEND_DISPLAY_NAME = "Wendland C2 Compact Blend"
WENDLAND_BLEND_DESCRIPTION = "Compact-support RBF partition between adjacent structures."
WENDLAND_BLEND_EQUATION = "phi(r)=(1-r)^4(4r+1); w=phi(1-t)/(phi(t)+phi(1-t))"
WENDLAND_BLEND_NOTE = (
    "Uses normalized Wendland C2 basis functions to produce a local, endpoint-preserving transition."
)
ADVANCED_BLEND_WIDTH_DEFAULT = 0.18
ADVANCED_BLEND_WIDTH_MINIMUM = 0.001
ADVANCED_BLEND_WIDTH_MAXIMUM = 2.0
ADVANCED_CENTER_SHIFT_DEFAULT = 0.0
ADVANCED_CENTER_SHIFT_MINIMUM = -1.0
ADVANCED_CENTER_SHIFT_MAXIMUM = 1.0
GRADIENT_FLOOR_DEFAULT = 0.001
GRADIENT_FLOOR_MINIMUM = 0.000001
GRADIENT_FLOOR_MAXIMUM = 1.0
NUMERICAL_EPSILON = 1.0e-12

