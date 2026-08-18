"""Constants for persisted Gradient coordinate-system state."""

GRADIENT_COORDINATE_SYSTEM_KEY = "gradient_coord_system"
GRADIENT_DEFAULT_COORDINATE_SYSTEM = "cartesian"
GRADIENT_COORDINATE_SYSTEMS = frozenset({
    GRADIENT_DEFAULT_COORDINATE_SYSTEM,
    "cylindrical",
    "spherical",
})

