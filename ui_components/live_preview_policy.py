from __future__ import annotations

from dataclasses import dataclass

from ui_components.live_preview_policy_constants import (
    CUSTOM_FIELD_LIVE_PREVIEW_KEY,
    CUSTOM_FIELD_MODE,
    LIVE_PREVIEW_KEY_TEMPLATE,
)


@dataclass(frozen=True)
class LivePreviewScheduleInput:
    """Input required to decide live preview scheduling."""

    mode: str
    current_mode: str
    live_preview_enabled: bool
    sender_is_toggle: bool
    visual_preview_active: bool
    current_model_exists: bool


@dataclass(frozen=True)
class LivePreviewScheduleDecision:
    """Actions the main window should apply after a live preview change."""

    should_discard_reset: bool = False
    should_hide_visual_preview: bool = False
    should_show_preview_hint: bool = False
    should_mark_reset_pending: bool = False
    next_live_preview_mode: str | None = None
    should_start_timer: bool = False


class LivePreviewPolicy:
    """Owns live preview toggle keys and scheduling decisions."""

    def toggle_key(self, mode: str) -> str:
        """Return the input key for a mode's live preview toggle."""
        if mode == CUSTOM_FIELD_MODE:
            return CUSTOM_FIELD_LIVE_PREVIEW_KEY
        return LIVE_PREVIEW_KEY_TEMPLATE.format(mode=mode)

    def schedule(self, input_data: LivePreviewScheduleInput) -> LivePreviewScheduleDecision:
        """Return the live preview action for the current UI state."""
        if not input_data.live_preview_enabled:
            return self._disabled_decision(input_data)
        if input_data.current_mode != input_data.mode:
            return LivePreviewScheduleDecision()
        return LivePreviewScheduleDecision(
            should_mark_reset_pending=input_data.sender_is_toggle,
            next_live_preview_mode=input_data.mode,
            should_start_timer=True,
        )

    def _disabled_decision(self, input_data: LivePreviewScheduleInput) -> LivePreviewScheduleDecision:
        return LivePreviewScheduleDecision(
            should_discard_reset=True,
            should_hide_visual_preview=input_data.visual_preview_active,
            should_show_preview_hint=(
                input_data.visual_preview_active and not input_data.current_model_exists
            ),
        )
