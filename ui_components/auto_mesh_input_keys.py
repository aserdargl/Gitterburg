AUTO_MESH_CELL_INPUT_KEYS = {
    "Anisotropic": ("aniso_cx", "aniso_cy", "aniso_cz"),
    "Custom Field": ("cf_cell",),
    "Equation": (),
    "Gradient": ("g_cell",),
    "Graded": ("gr_xs", "gr_xe", "gr_ys", "gr_ye", "gr_zs", "gr_ze"),
    "Hierarchic": ("hi_c1", "hi_c2"),
    "Hybrid": ("hy_cell",),
}

AUTO_MESH_THICKNESS_INPUT_KEYS = {
    "Folded Plate Structures": ("folded_thickness",),
    "Shell Structures": ("shell_thickness",),
    "Waffle Slabs": (
        "waffle_top_thickness",
        "waffle_rib_width",
        "waffle_rib_depth",
    ),
    "Weierstrass Implicit": ("Weierstrass Implicit_thickness",),
    "Weierstrass Parametric": ("Weierstrass Parametric_thickness",),
}

