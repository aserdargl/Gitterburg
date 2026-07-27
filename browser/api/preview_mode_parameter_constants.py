"""Defaults and accepted values for browser preview mode parameters."""

GRADIENT_DEFAULTS = {
    "gradient_mode": "density",
    "gradient_coord_system": "cartesian",
    "gradient_helical_enabled": False,
    "gradient_helical_turns": 1.0,
    "gradient_helical_soft": False,
    "gradient_helical_softness": 1.1,
    "cp_density": 30.0,
    "grad_x": False, "x_start": 80.0, "x_end": 15.0,
    "grad_y": False, "y_start": 80.0, "y_end": 15.0,
    "grad_z": True, "z_start": 80.0, "z_end": 15.0,
}
GRADIENT_BOOLEAN_KEYS = frozenset({
    "gradient_helical_enabled", "gradient_helical_soft", "grad_x", "grad_y", "grad_z",
})
GRADIENT_TEXT_OPTIONS = {
    "gradient_mode": frozenset({"density", "cell_pitch"}),
    "gradient_coord_system": frozenset({"cartesian", "cylindrical", "spherical"}),
}
ANISOTROPIC_DEFAULTS = {"cell_x": 1.5, "cell_y": 1.0, "cell_z": 0.5}

