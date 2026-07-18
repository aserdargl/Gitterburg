from services.cad_sketch_mode import CAD_SKETCH_MODE
from services.cad_structure_modes import CAD_STRUCTURE_MODES
from services.multiple_design_constants import MULTIPLE_MAIN_TAB, MULTIPLE_MODE
from services.texture.surface_style_catalog import SURFACE_FINISH_MODE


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
    ("porous", "Porous"),
    (MULTIPLE_MAIN_TAB, MULTIPLE_MODE),
    ("fusion", "Fusion"),
    ("advanced", "Advanced"),
    ("regions", "CAD"),
    ("mesh", "Mesh"),
    ("texture", "Texture"),
    ("printing", "3D Printing"),
]

SUB_TABS = {
    "advanced": [
        "Equation",
        "Weierstrass Parametric",
        "Weierstrass Implicit",
    ],
    "regions": [
        "Region Studio",
        CAD_SKETCH_MODE,
        *CAD_STRUCTURE_MODES,
        "Contacts",
    ],
    "texture": [
        "Texture Studio",
        SURFACE_FINISH_MODE,
    ],
    "mesh": [
        "Surface Mesh",
    ],
    "printing": [
        "FDM",
    ],
    "lattice": [
        "Normal",
        "Gradient",
        "Hybrid",
        "Anisotropic",
        "Graded",
        "Shift",
        "Hierarchic",
        "Wall Layers",
    ],
    "tpms": [
        "Normal",
        "Gradient",
        "Hybrid",
        "Anisotropic",
        "Graded",
        "Shift",
        "Hierarchic",
        "Wall Layers",
        "Core Layers",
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
    MULTIPLE_MAIN_TAB: [
        MULTIPLE_MODE,
    ],
    "fusion": [
        "Fusion",
    ],
}

PLACEHOLDER_MODES = {
    *FUSION_PLACEHOLDER_MODES,
    "FDM",
}

NON_GENERATIVE_MODES = {
    "FDM",
    "Surface Mesh",
    "Texture Studio",
    CAD_SKETCH_MODE,
}

MODE_TITLES = {
    "Texture Studio": "Texture",
    SURFACE_FINISH_MODE: "Surface",
    "Surface Mesh": "Surface Mesh",
    "FDM": "FDM",
    "Region Studio": "Region Studio",
    CAD_SKETCH_MODE: "CAD Sketch",
    "Contacts": "Contacts",
    "CAD TPMS": "TPMS",
    "CAD Lattice": "Lattice",
    "CAD Porous": "Porous",
    "Equation": "Equation",
    "Weierstrass Parametric": "W. Parametric",
    "Weierstrass Implicit": "W. Implicit",
    "Normal": "Normal",
    "Gradient": "Gradient",
    "Hybrid": "Hybrid",
    "Anisotropic": "Anisotropic",
    "Graded": "Cell Size Grading",
    "Shift": "Shift",
    "Hierarchic": "Hierarchic",
    "Wall Layers": "Wall Layers",
    "Voronoi Cell": "Voronoi",
    "Advanced Voronoi": "Adv. Voronoi",
    "Stochastic Foam": "Stochastik F.",
    "Gaussian Random Field": "Gaussian RF",
    "Reaction-Diffusion": "RD",
    "Wang Tile": "Wang Tile",
    "Stochastic Reconstruction": "Stochastic R.",
    "Spinodal / Cahn-Hilliard": "Spinodal / CH",
    MULTIPLE_MODE: MULTIPLE_MODE,
    "Custom Field": "Custom Field",
    "Fusion": "Fusion",
    "Linear": "Linear",
    "Sigmoid": "Sigmoid",
    "Radial": "Radial",
    "Periodic": "Periodic",
    "IQ Smooth Min": "IQ Smooth Min",
    "Threshold Grading": "Threshold Grading",
    "R-Function": "R-Function",
    "Core Layers": "Core Layers",
    "Union": "Union",
    "Intersection": "Intersection",
    "Difference": "Difference",
    "Masking / Spatial Partitioning": "Masking / Spatial Partitioning",
}
