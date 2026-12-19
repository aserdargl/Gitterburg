from modules.printing.catalog import NON_GENERATIVE_MODES as PRINTING_NON_GENERATIVE, PLACEHOLDER_MODES as PRINTING_PLACEHOLDERS
from modules.texture.catalog import NON_GENERATIVE_MODES as TEXTURE_NON_GENERATIVE
from services.fusion_mode_constants import FUSION_NESTED_MODE, FUSION_STANDARD_MODE
from services.multiple_design_constants import MULTIPLE_MAIN_TAB, MULTIPLE_MODE
from services.texture.surface_style_catalog import PATTERN_MODE, TEXTURE_STUDIO_MODE
from modules.porous.catalog import MAIN_TAB as POROUS_MAIN_TAB, MODES as POROUS_SUB_TABS
from modules.printing.catalog import FDM_MAIN_TAB, SLA_MAIN_TAB, TAB_BY_MODE as PRINTING_TAB_BY_MODE
from modules.texture.catalog import MAIN_TAB as TEXTURE_MAIN_TAB, MODES as TEXTURE_SUB_TABS
from modules.cad.catalog import MAIN_TAB as CAD_MAIN_TAB, MODES as CAD_SUB_TABS
from modules.tpms.catalog import MAIN_TAB as TPMS_MAIN_TAB, MODES as TPMS_SUB_TABS
from modules.truss.catalog import MAIN_TAB as TRUSS_MAIN_TAB, MODES as TRUSS_SUB_TABS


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
TPMS_MAIN_TAB_ID = TPMS_MAIN_TAB[0]

MAIN_TABS = [
    TRUSS_MAIN_TAB,
    TPMS_MAIN_TAB,
    ("morph", "Morph"),
    POROUS_MAIN_TAB,
    (MULTIPLE_MAIN_TAB, MULTIPLE_MODE),
    ("fusion", "Fusion"),
    ("weave", "Weave"),
    ("advanced", "Advanced"),
    CAD_MAIN_TAB,
    TEXTURE_MAIN_TAB,
    FDM_MAIN_TAB,
    SLA_MAIN_TAB,
]

SUB_TABS = {
    "morph": ["Gyroid-Diamond Morphing"],
    "weave": ["Weave"],
    "advanced": [
        "Equation",
        "Weierstrass Parametric",
        "Weierstrass Implicit",
    ],
    CAD_MAIN_TAB[0]: list(CAD_SUB_TABS),
    TEXTURE_MAIN_TAB[0]: list(TEXTURE_SUB_TABS),
    **{tab: [mode] for mode, tab in PRINTING_TAB_BY_MODE.items()},
    TRUSS_MAIN_TAB[0]: list(TRUSS_SUB_TABS),
    TPMS_MAIN_TAB[0]: list(TPMS_SUB_TABS),
    POROUS_MAIN_TAB[0]: list(POROUS_SUB_TABS),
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
    *PRINTING_PLACEHOLDERS,
}

NON_GENERATIVE_MODES = {
    "Weave",
    *PRINTING_NON_GENERATIVE,
    *TEXTURE_NON_GENERATIVE,
}

MODE_TITLES = {
    "Gyroid-Diamond Morphing": "Morph",
    TEXTURE_STUDIO_MODE: "Texture",
    PATTERN_MODE: "Architecture",
    "FDM": "FDM",
    "SLA": "SLA",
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
