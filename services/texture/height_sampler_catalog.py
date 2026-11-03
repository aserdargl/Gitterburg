"""Single-source catalog of procedural Texture height samplers."""

from services.texture.procedural_height import brick_height, fur_height, noise_height, stone_height, striped_height
from functools import partial
from services.texture.geometric_height import GEOMETRIC_TYPES, geometric_height
from services.texture.procedural_patterns import (
    carbon_height,
    diamond_height,
    dot_height,
    grid_height,
    hammered_height,
    hexagon_height,
    knurl_height,
    leather_height,
    ripple_height,
    voronoi_height,
    weave_height,
    wood_height,
)


HEIGHT_SAMPLERS = {
    **{kind: partial(geometric_height, shape=kind) for kind in GEOMETRIC_TYPES},
    "stripes": striped_height,
    "bricks": brick_height,
    "hexagons": hexagon_height,
    "dots": dot_height,
    "grid": grid_height,
    "knurling": knurl_height,
    "weave": weave_height,
    "diamonds": diamond_height,
    "noise": noise_height,
    "stone": stone_height,
    "fur": fur_height,
    "voronoi": voronoi_height,
    "leather": leather_height,
    "hammered": hammered_height,
    "wood": wood_height,
    "carbon": carbon_height,
    "ripples": ripple_height,
}
