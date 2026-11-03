from __future__ import annotations

from typing import Any
from services.generation_display_timing import display_step

@display_step("actor_build_seconds")
def create_render_mesh(dataset: Any, color: str, alpha: float = 1.0) -> Any:
    """Create an unmodified viewport actor from the generated mesh."""
    import vedo

    return vedo.Mesh(dataset, c=color, alpha=alpha)
