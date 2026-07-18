from __future__ import annotations

import numpy as np

from services.multiple_design_constants import MULTIPLE_SELECTION_HIGHLIGHT_MIX


def multiple_selection_highlight_enabled(owner) -> bool:
    """Return whether the Multiple active-sample preview highlight is enabled."""
    return bool(getattr(owner, "multiple_selection_highlight_enabled", True))


def selected_multiple_region_index(owner) -> int:
    """Return the selected Multiple sample index from the render owner."""
    return int(getattr(owner, "multiple_selected_index", 0))


def highlighted_rgb(rgb: np.ndarray, mix: float = MULTIPLE_SELECTION_HIGHLIGHT_MIX) -> np.ndarray:
    """Return a brighter RGB value for selected Multiple samples."""
    values = np.asarray(rgb, dtype=np.float32)
    values = values + (255.0 - values) * float(mix)
    return np.rint(np.clip(values, 0, 255)).astype(np.uint8)


def selected_region_highlight_color(color: str, index: int, owner, pv) -> str:
    """Return a brighter actor color when the region is the selected Multiple sample."""
    if not multiple_selection_highlight_enabled(owner):
        return color
    if int(index) != selected_multiple_region_index(owner):
        return color
    rgb = np.asarray(pv.Color(color).int_rgb, dtype=np.uint8)
    return _hex_from_rgb(highlighted_rgb(rgb))


def apply_selected_region_highlight(colors: np.ndarray, start: int, end: int, index: int, owner) -> None:
    """Brighten the selected Multiple region in-place when highlighting is enabled."""
    if not multiple_selection_highlight_enabled(owner):
        return
    if int(index) != selected_multiple_region_index(owner):
        return
    colors[start:end, :3] = highlighted_rgb(colors[start:end, :3])


def _hex_from_rgb(rgb: np.ndarray) -> str:
    values = [int(value) for value in np.asarray(rgb, dtype=np.uint8)[:3]]
    return "#{:02X}{:02X}{:02X}".format(*values)
