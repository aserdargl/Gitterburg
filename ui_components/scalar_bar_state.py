"""Persistent state contract for scalar color-bar appearance."""

from __future__ import annotations

import re

from ui_components.render_style_constants import (
    SCALAR_BAR_DEFAULT_FONT_FAMILY,
    SCALAR_BAR_DEFAULT_FONT_SIZE,
    SCALAR_BAR_DEFAULT_PALETTE,
    SCALAR_BAR_DEFAULT_POSITION,
    SCALAR_BAR_DEFAULT_PRECISION,
    SCALAR_BAR_DEFAULT_TEXT_BOLD,
    SCALAR_BAR_DEFAULT_TEXT_COLOR,
    SCALAR_BAR_DEFAULT_TEXT_ITALIC,
    SCALAR_BAR_DEFAULT_TITLE,
    SCALAR_BAR_FONT_OPTIONS,
    SCALAR_BAR_FONT_SIZE_MAX,
    SCALAR_BAR_FONT_SIZE_MIN,
    SCALAR_BAR_PRECISION_OPTIONS,
)


SCALAR_BAR_STATE_KEY = "scalar_bar_state"
_PALETTE_OPTIONS = {"smooth", "sharp", "thermal"}
_HEX_COLOR_PATTERN = re.compile(r"^#[0-9A-Fa-f]{6}$")


def collect_scalar_bar_state(owner) -> dict[str, object]:
    """Return normalized scalar-bar settings ready for JSON storage."""
    return {
        "title": _title(getattr(owner, "scalar_bar_title", SCALAR_BAR_DEFAULT_TITLE)),
        "position": list(_position(getattr(owner, "scalar_bar_position", SCALAR_BAR_DEFAULT_POSITION))),
        "precision": _precision(getattr(owner, "scalar_bar_precision", SCALAR_BAR_DEFAULT_PRECISION)),
        "font_family": _font_family(getattr(owner, "scalar_bar_font_family", SCALAR_BAR_DEFAULT_FONT_FAMILY)),
        "font_size": _font_size(getattr(owner, "scalar_bar_font_size", SCALAR_BAR_DEFAULT_FONT_SIZE)),
        "title_font_size": _font_size(getattr(owner, "scalar_bar_title_font_size", SCALAR_BAR_DEFAULT_FONT_SIZE)),
        "text_color": _text_color(getattr(owner, "scalar_bar_text_color", SCALAR_BAR_DEFAULT_TEXT_COLOR)),
        "bold": bool(getattr(owner, "scalar_bar_text_bold", SCALAR_BAR_DEFAULT_TEXT_BOLD)),
        "italic": bool(getattr(owner, "scalar_bar_text_italic", SCALAR_BAR_DEFAULT_TEXT_ITALIC)),
        "palette": _palette(getattr(owner, "scalar_palette_mode", SCALAR_BAR_DEFAULT_PALETTE)),
    }


def apply_scalar_bar_state(owner, state: object) -> None:
    """Apply persisted scalar-bar settings without triggering a render."""
    values = state if isinstance(state, dict) else {}
    owner.scalar_bar_title = _title(values.get("title"))
    owner.scalar_bar_position = _position(values.get("position"))
    owner.scalar_bar_precision = _precision(values.get("precision"))
    owner.scalar_bar_font_family = _font_family(values.get("font_family"))
    owner.scalar_bar_font_size = _font_size(values.get("font_size"))
    owner.scalar_bar_title_font_size = _font_size(values.get("title_font_size", owner.scalar_bar_font_size))
    owner.scalar_bar_text_color = _text_color(values.get("text_color"))
    owner.scalar_bar_text_bold = bool(values.get("bold", SCALAR_BAR_DEFAULT_TEXT_BOLD))
    owner.scalar_bar_text_italic = bool(values.get("italic", SCALAR_BAR_DEFAULT_TEXT_ITALIC))
    owner.scalar_palette_mode = _palette(values.get("palette"))


def request_scalar_bar_state_save(owner) -> None:
    """Schedule persistence through the shared application-state repository."""
    schedule = getattr(owner, "_schedule_left_panel_state_save", None)
    if callable(schedule):
        schedule()


def _title(value: object) -> str:
    return str(value or "").strip() or SCALAR_BAR_DEFAULT_TITLE


def _position(value: object) -> tuple[float, float]:
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        return SCALAR_BAR_DEFAULT_POSITION
    try:
        return tuple(max(0.0, min(1.0, float(item))) for item in value)
    except (TypeError, ValueError):
        return SCALAR_BAR_DEFAULT_POSITION


def _precision(value: object) -> int:
    available = {option for option, _label in SCALAR_BAR_PRECISION_OPTIONS}
    try:
        selected = int(value)
    except (TypeError, ValueError):
        return SCALAR_BAR_DEFAULT_PRECISION
    return selected if selected in available else SCALAR_BAR_DEFAULT_PRECISION


def _font_family(value: object) -> str:
    selected = str(value or "").lower()
    available = {key for key, _label, _files in SCALAR_BAR_FONT_OPTIONS}
    return selected if selected in available else SCALAR_BAR_DEFAULT_FONT_FAMILY


def _font_size(value: object) -> int:
    try:
        selected = int(value)
    except (TypeError, ValueError):
        return SCALAR_BAR_DEFAULT_FONT_SIZE
    return max(SCALAR_BAR_FONT_SIZE_MIN, min(SCALAR_BAR_FONT_SIZE_MAX, selected))


def _text_color(value: object) -> str:
    selected = str(value or "")
    return selected.upper() if _HEX_COLOR_PATTERN.fullmatch(selected) else SCALAR_BAR_DEFAULT_TEXT_COLOR


def _palette(value: object) -> str:
    selected = str(value or "").lower()
    return selected if selected in _PALETTE_OPTIONS else SCALAR_BAR_DEFAULT_PALETTE

