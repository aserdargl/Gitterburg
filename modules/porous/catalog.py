"""Stable navigation and collector identifiers owned by Porous."""

from __future__ import annotations

GAUSSIAN_RANDOM_FIELD_MODE = "Gaussian Random Field"
REACTION_DIFFUSION_MODE = "Reaction-Diffusion"
WANG_TILE_MODE = "Wang Tile"
STOCHASTIC_RECONSTRUCTION_MODE = "Stochastic Reconstruction"
SPINODAL_CAHN_HILLIARD_MODE = "Spinodal / Cahn-Hilliard"

ADVANCED_POROUS_MODES = (
    GAUSSIAN_RANDOM_FIELD_MODE,
    REACTION_DIFFUSION_MODE,
    WANG_TILE_MODE,
    STOCHASTIC_RECONSTRUCTION_MODE,
    SPINODAL_CAHN_HILLIARD_MODE,
)


MAIN_TAB = ("porous", "Porous")
STANDARD_MODES = frozenset({"Voronoi Cell", "Advanced Voronoi", "Stochastic Foam"})
MODES = (
    "Stochastic Foam",
    GAUSSIAN_RANDOM_FIELD_MODE,
    REACTION_DIFFUSION_MODE,
    "Voronoi Cell",
    "Advanced Voronoi",
    WANG_TILE_MODE,
    STOCHASTIC_RECONSTRUCTION_MODE,
    SPINODAL_CAHN_HILLIARD_MODE,
)
VALUE_COLLECTOR_METHODS = {
    "Voronoi Cell": "_collect_voronoi_values",
    "Advanced Voronoi": "_collect_advanced_voronoi_values",
    "Stochastic Foam": "_collect_stochastic_foam_values",
}
