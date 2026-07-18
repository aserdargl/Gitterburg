from __future__ import annotations

from dataclasses import dataclass

from ui_components.scalar_overlay_policy_constants import (
    SCALAR_OVERLAY_CSA_AVAILABLE_TOOLTIP,
    SCALAR_OVERLAY_CSA_UNAVAILABLE_TOOLTIP,
    SCALAR_OVERLAY_FIELD_AVAILABLE_TOOLTIP,
    SCALAR_OVERLAY_GRADIENT_TOOLTIP_KEY,
    SCALAR_OVERLAY_GRADIENT_UNAVAILABLE_KEY,
    SCALAR_OVERLAY_MODE_CSA,
    SCALAR_OVERLAY_MODE_FIELD,
    SCALAR_OVERLAY_MODE_GRADIENT,
    SCALAR_OVERLAY_NO_FIELD_TOOLTIP,
)


@dataclass(frozen=True)
class ScalarButtonState:
    """State to apply to a scalar overlay button."""

    is_enabled: bool
    is_checked: bool
    tooltip: str
    translate_tooltip: bool = False


@dataclass(frozen=True)
class ScalarOverlayButtonInput:
    """Current scalar overlay availability and enabled flags."""

    current_model_exists: bool
    visual_preview_active: bool
    gradient_data_available: bool
    csa_data_available: bool
    field_data_available: bool
    gradient_enabled: bool
    csa_enabled: bool
    field_view_enabled: bool


@dataclass(frozen=True)
class ScalarOverlayButtonDecision:
    """Normalized scalar overlay button state."""

    gradient_enabled: bool
    csa_enabled: bool
    field_view_enabled: bool
    gradient_button: ScalarButtonState
    csa_button: ScalarButtonState
    field_button: ScalarButtonState


@dataclass(frozen=True)
class ScalarOverlayModeInput:
    """Input required to apply a requested scalar overlay mode."""

    requested_mode: str | None
    current_model_exists: bool
    gradient_data_available: bool
    csa_data_available: bool
    field_data_available: bool


@dataclass(frozen=True)
class ScalarOverlayModeDecision:
    """Normalized scalar overlay mode state."""

    gradient_enabled: bool
    csa_enabled: bool
    field_view_enabled: bool
    gradient_button_enabled: bool
    csa_button_enabled: bool
    field_button_enabled: bool
    should_render: bool


class ScalarOverlayPolicy:
    """Owns scalar overlay availability and selection rules."""

    def button_state(self, input_data: ScalarOverlayButtonInput) -> ScalarOverlayButtonDecision:
        """Return normalized button state for gradient and field overlays."""
        available = self._overlay_available(input_data)
        gradient_available = bool(available and input_data.gradient_data_available)
        csa_available = bool(available and input_data.csa_data_available)
        field_available = bool(available and input_data.field_data_available)
        gradient_enabled, csa_enabled, field_enabled = self._normalized_enabled(input_data, gradient_available, csa_available, field_available)
        return ScalarOverlayButtonDecision(
            gradient_enabled=gradient_enabled,
            csa_enabled=csa_enabled,
            field_view_enabled=field_enabled,
            gradient_button=self._gradient_button(available, gradient_available, gradient_enabled),
            csa_button=self._csa_button(csa_available, csa_enabled),
            field_button=self._field_button(field_available, field_enabled),
        )

    def mode_state(self, input_data: ScalarOverlayModeInput) -> ScalarOverlayModeDecision:
        """Return normalized state for a requested scalar overlay mode."""
        mode = self._normalized_mode(input_data)
        return ScalarOverlayModeDecision(
            gradient_enabled=mode == SCALAR_OVERLAY_MODE_GRADIENT,
            csa_enabled=mode == SCALAR_OVERLAY_MODE_CSA,
            field_view_enabled=mode == SCALAR_OVERLAY_MODE_FIELD,
            gradient_button_enabled=input_data.gradient_data_available,
            csa_button_enabled=input_data.csa_data_available,
            field_button_enabled=input_data.field_data_available,
            should_render=input_data.current_model_exists,
        )

    def _overlay_available(self, input_data: ScalarOverlayButtonInput) -> bool:
        return input_data.current_model_exists and not input_data.visual_preview_active

    def _normalized_enabled(
        self, input_data: ScalarOverlayButtonInput, gradient_available: bool, csa_available: bool, field_available: bool
    ) -> tuple[bool, bool, bool]:
        gradient_enabled = input_data.gradient_enabled and gradient_available
        csa_enabled = input_data.csa_enabled and csa_available
        field_enabled = input_data.field_view_enabled and field_available
        if gradient_enabled:
            csa_enabled = False
            field_enabled = False
        elif csa_enabled:
            field_enabled = False
        return gradient_enabled, csa_enabled, field_enabled

    def _gradient_button(
        self, available: bool, gradient_available: bool, gradient_enabled: bool
    ) -> ScalarButtonState:
        if gradient_available:
            return ScalarButtonState(True, gradient_enabled, SCALAR_OVERLAY_GRADIENT_TOOLTIP_KEY, True)
        tooltip = SCALAR_OVERLAY_NO_FIELD_TOOLTIP if available else SCALAR_OVERLAY_GRADIENT_UNAVAILABLE_KEY
        return ScalarButtonState(False, False, tooltip, not available)

    def _field_button(self, field_available: bool, field_enabled: bool) -> ScalarButtonState:
        tooltip = SCALAR_OVERLAY_FIELD_AVAILABLE_TOOLTIP if field_available else SCALAR_OVERLAY_NO_FIELD_TOOLTIP
        return ScalarButtonState(field_available, field_enabled, tooltip)

    def _csa_button(self, csa_available: bool, csa_enabled: bool) -> ScalarButtonState:
        tooltip = SCALAR_OVERLAY_CSA_AVAILABLE_TOOLTIP if csa_available else SCALAR_OVERLAY_CSA_UNAVAILABLE_TOOLTIP
        return ScalarButtonState(csa_available, csa_enabled, tooltip)

    def _normalized_mode(self, input_data: ScalarOverlayModeInput) -> str | None:
        mode = input_data.requested_mode
        if mode not in {SCALAR_OVERLAY_MODE_GRADIENT, SCALAR_OVERLAY_MODE_CSA, SCALAR_OVERLAY_MODE_FIELD, None}:
            mode = None
        if mode == SCALAR_OVERLAY_MODE_GRADIENT and not input_data.gradient_data_available:
            return None
        if mode == SCALAR_OVERLAY_MODE_CSA and not input_data.csa_data_available:
            return None
        if mode == SCALAR_OVERLAY_MODE_FIELD and not input_data.field_data_available:
            return None
        return mode
