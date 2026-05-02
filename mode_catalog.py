FUSION_GROUPS = {
    "Mathematical Blending": [
        "Linear",
        "Sigmoid",
        "Radial",
        "Periodic",
        "IQ Smooth Min",
        "Threshold Grading",
        "R-Function",
    ],
    "Voxel-Based Boolean": [
        "Union",
        "Intersection",
        "Difference",
        "Masking / Spatial Partitioning",
    ],
}

FUSION_METHOD_DEFAULTS = {
    "Linear": "Linear Interpolation (Lerp)",
    "Sigmoid": "Hermite Interpolation / Smoothstep",
    "Radial": "Gaussian Local Transition",
    "Periodic": "Periodic Oscillatory Blend",
    "IQ Smooth Min": "Polynomial Smooth Boolean / IQ Smooth Min",
    "Threshold Grading": "Thickness Grading / Threshold Grading",
    "R-Function": "R-Function Based Merge",
    "Union": "Voxel Boolean Union",
    "Intersection": "Voxel Boolean Intersection",
    "Difference": "Voxel Boolean Difference",
    "Masking / Spatial Partitioning": "Masking / Spatial Partitioning",
}

FUSION_PLACEHOLDER_MODES = set()

MAIN_TABS = [
    ("lattice", "Lattice"),
    ("tpms", "TPMS"),
    ("auxetic", "Auxetic"),
    ("porous", "Porous"),
    ("fusion", "Fusion"),
    ("regions", "CAD"),
]

SUB_TABS = {
    "regions": [
        "Region Studio",
        "Contacts",
    ],
    "lattice": [
        "Normal",
        "Gradient",
        "Hybrid",
        "Anisotropic",
        "Graded",
        "Shift",
        "Hierarchic",
    ],
    "tpms": [
        "Normal",
        "Gradient",
        "Hybrid",
        "Anisotropic",
        "Graded",
        "Shift",
        "Hierarchic",
        "Custom Field",
    ],
    "porous": [
        "Stochastic Foam",
        "Gaussian Random Field",
        "Reaction-Diffusion",
        "Voronoi Cell",
        "Advanced Voronoi",
        "Wang Tile",
        "Stochastic Reconstruction",
        "Spinodal / Cahn-Hilliard",
    ],
    "auxetic": [
        "Auxetic",
        "Gradient",
        "Hybrid",
        "Anisotropic",
        "Graded",
        "Shift",
        "Hierarchic",
    ],
    "fusion": [
        *FUSION_GROUPS["Mathematical Blending"],
        *FUSION_GROUPS["Voxel-Based Boolean"],
    ],
}

PLACEHOLDER_MODES = {
    *FUSION_PLACEHOLDER_MODES,
}

MODE_TITLES = {
    "Region Studio": "Region Studio",
    "Contacts": "Contacts",
    "Normal": "Normal",
    "Gradient": "Gradient",
    "Hybrid": "Hybrid",
    "Anisotropic": "Anisotropic",
    "Graded": "Cell Size Grading",
    "Shift": "Shift",
    "Auxetic": "Auxetic",
    "Hierarchic": "Hierarchic",
    "Voronoi Cell": "Voronoi",
    "Advanced Voronoi": "Advanced Voronoi",
    "Stochastic Foam": "Stochastic Foam",
    "Gaussian Random Field": "Gaussian RF",
    "Reaction-Diffusion": "Reaction-Diffusion",
    "Wang Tile": "Wang Tile",
    "Stochastic Reconstruction": "Stochastic Recon",
    "Spinodal / Cahn-Hilliard": "Spinodal / CH",
    "Custom Field": "Custom Field",
    "Linear": "Linear",
    "Sigmoid": "Sigmoid",
    "Radial": "Radial",
    "Periodic": "Periodic",
    "IQ Smooth Min": "IQ Smooth Min",
    "Threshold Grading": "Threshold Grading",
    "R-Function": "R-Function",
    "Union": "Union",
    "Intersection": "Intersection",
    "Difference": "Difference",
    "Masking / Spatial Partitioning": "Masking / Spatial Partitioning",
}
