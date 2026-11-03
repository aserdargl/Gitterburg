"""Single-source definitions for Texture Studio operations."""

TEXTURE_STUDIO_MODE = "Texture Studio"
PATTERN_MODE = "Pattern"
TEXTURE_WORKSPACE_MODES = frozenset({TEXTURE_STUDIO_MODE, PATTERN_MODE})
TEXTURE_PATTERN_PREFIX = PATTERN_MODE

TEXTURE_OPERATION_RELIEF = "relief"
TEXTURE_OPERATION_ROUGHNESS = "roughness"
TEXTURE_OPERATION_EQUATION = "equation"
TEXTURE_OPERATIONS = (
    TEXTURE_OPERATION_RELIEF,
    TEXTURE_OPERATION_ROUGHNESS,
    TEXTURE_OPERATION_EQUATION,
    "coating",
)
TEXTURE_OPERATION_LABELS = ("Relief", "Roughness", "Equation", "3D Coating")

TEXTURE_RELIEF_OPTIONS = ("Striped Wave", "Brick Relief", "Hexagons", "Dots", "Grid", "Knurling", "Weave", "Diamonds", "Custom Image...", "Circle", "Square", "Hexagon", "Triangle")
TEXTURE_RELIEF_TYPES = ("stripes", "bricks", "hexagons", "dots", "grid", "knurling", "weave", "diamonds", "custom", "circle", "square", "hexagon", "triangle")
TEXTURE_ROUGHNESS_OPTIONS = ("Perlin Noise", "Stone", "Fur-like", "Voronoi", "Leather", "Hammered", "Wood Grain", "Carbon Fiber", "Ripples")
TEXTURE_ROUGHNESS_TYPES = ("noise", "stone", "fur", "voronoi", "leather", "hammered", "wood", "carbon", "ripples")

TEXTURE_PROJECTION_MODES = ("3d_procedural", "x", "y", "z", "triplanar", "cubic", "cylindrical", "spherical")
TEXTURE_PROJECTION_LABELS = ("Volume 3D", "X Axis", "Y Axis", "Z Axis", "Triplanar", "Cubic", "Cylindrical", "Spherical")
TEXTURE_PROJECTION_LABELS_TR = ("Hacim 3B", "X Ekseni", "Y Ekseni", "Z Ekseni", "Triplanar", "Kubik", "Silindirik", "Kuresel")
