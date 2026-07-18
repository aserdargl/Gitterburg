"""Shared Texture Studio surface-finish definitions."""

TEXTURE_STUDIO_MODE = "Texture Studio"
SURFACE_FINISH_MODE = "Surface Finishes"
TEXTURE_WORKSPACE_MODES = frozenset({TEXTURE_STUDIO_MODE, SURFACE_FINISH_MODE})

SURFACE_STYLE_LABELS = (
    "Stone Wall",
    "Brick Masonry",
    "Fur-like Relief",
)
SURFACE_STYLE_TEXTURE_TYPES = {
    "Stone Wall": "stone",
    "Brick Masonry": "bricks",
    "Fur-like Relief": "fur",
}

