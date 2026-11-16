"""Mode-to-collector registrations for main-window value collection."""

from modules.porous.catalog import VALUE_COLLECTOR_METHODS
from modules.tpms.catalog import VALUE_COLLECTOR_METHODS as TPMS_VALUE_COLLECTOR_METHODS

SPECIAL_MODE_COLLECTOR_METHODS = {
    **VALUE_COLLECTOR_METHODS,
    **TPMS_VALUE_COLLECTOR_METHODS,
    "Equation": "_collect_equation_values",
    "Weierstrass Parametric": "_collect_weierstrass_values",
    "Weierstrass Implicit": "_collect_weierstrass_values",
    "Waffle Slabs": "_collect_waffle_values",
    "Folded Plate Structures": "_collect_folded_plate_values",
    "Shell Structures": "_collect_shell_values",
    "Wall Layers": "_collect_wall_layer_values",
    "Architecture Regions": "_collect_architecture_regions_values",
}

FAMILY_MODE_COLLECTOR_METHODS = {
    "Anisotropic": "_collect_anisotropic_values",
    "Gradient": "_collect_gradient_values",
    "Graded": "_collect_graded_values",
    "Hybrid": "_collect_hybrid_values",
    "Advanced": "_collect_advanced_assembly_values",
    "Hierarchic": "_collect_hierarchic_values",
    "Shift": "_collect_shift_values",
}

FAMILY_MODES = frozenset({
    "Anisotropic", "Gradient", "Graded",
    "Advanced", "Architecture Regions", "Hierarchic", "Hybrid", "Normal", "Shift", "Wall Layers",
})

WEIERSTRASS_IMPLICIT_MODE = "Weierstrass Implicit"
