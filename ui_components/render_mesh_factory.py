from __future__ import annotations

from typing import Any

def create_render_mesh(dataset: Any, color: str, alpha: float = 1.0) -> Any:
    """Create an unmodified viewport actor from the generated mesh."""
    import vedo

    return vedo.Mesh(dataset, c=color, alpha=alpha)
