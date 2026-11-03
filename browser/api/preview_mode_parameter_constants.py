"""Defaults and accepted values for browser preview mode parameters."""

GRADIENT_DEFAULTS = {
    "gradient_mode": "density",
    "gradient_coord_system": "cartesian",
    "gradient_helical_enabled": False,
    "gradient_helical_turns": 1.0,
    "gradient_helical_soft": False,
    "gradient_helical_softness": 1.1,
    "cp_density": 30.0,
    "gradient_profile_enabled": False,
    "gradient_profile_axis": "z",
    "gradient_profile_points": [],
    "grad_x": False, "x_start": 80.0, "x_middle": None, "x_end": 15.0,
    "grad_y": False, "y_start": 80.0, "y_middle": None, "y_end": 15.0,
    "grad_z": True, "z_start": 80.0, "z_middle": None, "z_end": 15.0,
}
GRADIENT_BOOLEAN_KEYS = frozenset({
    "gradient_helical_enabled", "gradient_helical_soft", "gradient_profile_enabled",
    "grad_x", "grad_y", "grad_z",
})
GRADIENT_OPTIONAL_NUMERIC_KEYS = frozenset({"x_middle", "y_middle", "z_middle"})
GRADIENT_TEXT_OPTIONS = {
    "gradient_mode": frozenset({"density", "cell_pitch"}),
    "gradient_coord_system": frozenset({"cartesian", "cylindrical", "spherical"}),
    "gradient_profile_axis": frozenset({"x", "y", "z", "xyz"}),
}
ANISOTROPIC_DEFAULTS = {"cell_x": 1.5, "cell_y": 1.0, "cell_z": 0.5}
