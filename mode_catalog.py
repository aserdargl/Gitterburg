from services.fusion_mode_constants import FUSION_NESTED_MODE, FUSION_STANDARD_MODE
from services.multiple_design_constants import MULTIPLE_MAIN_TAB, MULTIPLE_MODE
from services.texture.surface_style_catalog import PATTERN_MODE, TEXTURE_STUDIO_MODE
from constants import TRUSS_LATTICE_LABEL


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
TPMS_MAIN_TAB_ID = "tpms"

MAIN_TABS = [
    ("lattice", TRUSS_LATTICE_LABEL),
    (TPMS_MAIN_TAB_ID, "TPMS"),
    ("porous", "Porous"),
    (MULTIPLE_MAIN_TAB, MULTIPLE_MODE),
    ("fusion", "Fusion"),
    ("advanced", "Advanced"),
    ("regions", "CAD"),
    ("topology", "Topology"),
    ("texture", "Texture"),
    ("printing", "3D Printing"),
]

SUB_TABS = {
    "topology": ["Topology Optimization"],
    "advanced": [
        "Equation",
        "Weierstrass Parametric",
        "Weierstrass Implicit",
    ],
    "regions": [
        "Region Studio",
        "Contacts",
    ],
    "texture": [
        TEXTURE_STUDIO_MODE,
        PATTERN_MODE,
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
        "Architecture Regions",
        "Advanced",
    ],
    TPMS_MAIN_TAB_ID: [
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
        "Architecture Regions",
        "Advanced",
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
        FUSION_STANDARD_MODE,
        FUSION_NESTED_MODE,
    ],
}

TPMS_MODES = tuple(SUB_TABS[TPMS_MAIN_TAB_ID])

PLACEHOLDER_MODES = {
    *FUSION_PLACEHOLDER_MODES,
    "FDM",
}

NON_GENERATIVE_MODES = {
    "Topology Optimization",
    "FDM",
    TEXTURE_STUDIO_MODE,
    PATTERN_MODE,
}

MODE_TITLES = {
    "Topology Optimization": "Topology",
    TEXTURE_STUDIO_MODE: "Texture",
    PATTERN_MODE: "Architecture",
    "FDM": "FDM",
    "Region Studio": "Studio",
    "Contacts": "Contacts",
    "Equation": "Equation",
    "Weierstrass Parametric": "W. Parametric",
    "Weierstrass Implicit": "W. Implicit",
    "Normal": "Normal",
    "Gradient": "Gradient",
    "Hybrid": "Hybrid",
    "Anisotropic": "Anisotropic",
    "Graded": "Cell Size",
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
    FUSION_STANDARD_MODE: "Fusion",
    FUSION_NESTED_MODE: "Nested",
    "Linear": "Linear",
    "Sigmoid": "Sigmoid",
    "Radial": "Radial",
    "Periodic": "Periodic",
    "IQ Smooth Min": "IQ Smooth Min",
    "Threshold Grading": "Threshold Grading",
    "R-Function": "R-Function",
    "Core Layers": "Core Layers",
    "Architecture Regions": "Regions",
    "Advanced": "Assembly",
    "Union": "Union",
    "Intersection": "Intersection",
    "Difference": "Difference",
    "Masking / Spatial Partitioning": "Masking / Spatial Partitioning",
}
