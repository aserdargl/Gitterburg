"""Mode-to-collector registrations for main-window value collection."""

SPECIAL_MODE_COLLECTOR_METHODS = {
    "Equation": "_collect_equation_values",
    "Weierstrass Parametric": "_collect_weierstrass_values",
    "Weierstrass Implicit": "_collect_weierstrass_values",
    "Waffle Slabs": "_collect_waffle_values",
    "Folded Plate Structures": "_collect_folded_plate_values",
    "Shell Structures": "_collect_shell_values",
    "Custom Field": "_collect_custom_field_values",
    "Wall Layers": "_collect_wall_layer_values",
    "Voronoi Cell": "_collect_voronoi_values",
    "Advanced Voronoi": "_collect_advanced_voronoi_values",
    "Stochastic Foam": "_collect_stochastic_foam_values",
}

FAMILY_MODE_COLLECTOR_METHODS = {
    "Anisotropic": "_collect_anisotropic_values",
    "Gradient": "_collect_gradient_values",
    "Graded": "_collect_graded_values",
    "Hybrid": "_collect_hybrid_values",
    "Hierarchic": "_collect_hierarchic_values",
    "Shift": "_collect_shift_values",
    "Auxetic": "_collect_auxetic_values",
}

FAMILY_MODES = frozenset({
    "Anisotropic", "Auxetic", "Gradient", "Graded",
    "Hierarchic", "Hybrid", "Normal", "Shift",
})

WEIERSTRASS_IMPLICIT_MODE = "Weierstrass Implicit"

