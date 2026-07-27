"""Applied-brick cell coloring for the Texture viewport."""

from __future__ import annotations

from services.texture.advanced_brick_visual_constants import (
    ADVANCED_BRICK_REGION_ARRAY,
    ADVANCED_BRICK_REGION_BASE,
    ADVANCED_BRICK_REGION_RELIEF,
)


def apply_texture_brick_cell_colors(actor_mesh, display_mesh, base_color: str, brick_color: str) -> bool:
    """Color applied brick cells independently from their supporting wall."""
    if ADVANCED_BRICK_REGION_ARRAY not in display_mesh.cell_data:
        return False
    actor_mesh.cmap(
        [base_color, brick_color],
        ADVANCED_BRICK_REGION_ARRAY,
        on="cells",
        vmin=ADVANCED_BRICK_REGION_BASE,
        vmax=ADVANCED_BRICK_REGION_RELIEF,
        n_colors=2,
    )
    return True

