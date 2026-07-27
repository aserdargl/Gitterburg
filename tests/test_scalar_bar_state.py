"""Tests for persistent scalar color-bar appearance state."""

from types import SimpleNamespace

from ui_components.scalar_bar_state import (
    apply_scalar_bar_state,
    collect_scalar_bar_state,
    request_scalar_bar_state_save,
)


def test_scalar_bar_appearance_roundtrip() -> None:
    """Every user-editable color-bar appearance value must survive a roundtrip."""
    source = SimpleNamespace(
        scalar_bar_title="CSA",
        scalar_bar_position=(0.42, 0.27),
        scalar_bar_precision=4,
        scalar_bar_font_family="cambria",
        scalar_bar_font_size=14,
        scalar_bar_title_font_size=15,
        scalar_bar_text_color="#7F1D1D",
        scalar_bar_text_bold=True,
        scalar_bar_text_italic=True,
        scalar_palette_mode="thermal",
    )
    restored = SimpleNamespace()
    apply_scalar_bar_state(restored, collect_scalar_bar_state(source))
    assert collect_scalar_bar_state(restored) == collect_scalar_bar_state(source)


def test_invalid_scalar_bar_state_returns_safe_defaults() -> None:
    """Malformed persisted values must not break startup or styling."""
    owner = SimpleNamespace()
    apply_scalar_bar_state(owner, {"font_size": 99, "position": "bad", "text_color": "bad"})
    state = collect_scalar_bar_state(owner)
    assert state["font_size"] == 16
    assert state["position"] == [0.86, 0.17]
    assert state["text_color"] == "#2A2A2A"


def test_scalar_bar_change_requests_shared_state_save() -> None:
    """Menus must persist through the existing debounced application-state path."""
    calls = []
    owner = SimpleNamespace(_schedule_left_panel_state_save=lambda: calls.append(True))
    request_scalar_bar_state_save(owner)
    assert calls == [True]

