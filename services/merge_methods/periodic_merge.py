from __future__ import annotations

from typing import Mapping

import numpy as np

from .base_merge_method import (
    BaseMergeMethod,
    MergeContext,
    MergeFieldState,
    MergeMethodParameter,
    clamp01,
    interpolated_merge_state,
    smoothstep,
    transition_coordinate,
)
from .periodic_merge_constants import (
    PERIODIC_AMPLITUDE_DEFAULT,
    PERIODIC_AMPLITUDE_MAXIMUM,
    PERIODIC_AMPLITUDE_MINIMUM,
    PERIODIC_BLEND_WIDTH_DEFAULT,
    PERIODIC_BLEND_WIDTH_MAXIMUM,
    PERIODIC_BLEND_WIDTH_MINIMUM,
    PERIODIC_FREQUENCY_DEFAULT,
    PERIODIC_FREQUENCY_MAXIMUM,
    PERIODIC_FREQUENCY_MINIMUM,
    PERIODIC_MERGE_EQUATION,
    PERIODIC_PHASE_DEFAULT,
    PERIODIC_PHASE_MAXIMUM,
    PERIODIC_PHASE_MINIMUM,
)


class PeriodicMergeMethod(BaseMergeMethod):
    key = "periodic"
    display_name = "Periodic Oscillatory Blend"
    short_description = "Periodic blending that alternates the two structures across the merge corridor."
    equation_text = PERIODIC_MERGE_EQUATION
    academic_note = "Useful for banded or wavering fusion zones where the transition should rhythmically alternate between adjacent fields."
    domain = "Oscillatory implicit-field interpolation."
    exactness = "Periodic sampled-field transition approximation."
    limitations = ("Can introduce repeated transition bands; it is not a homogenization model.",)

    def parameter_definitions(self) -> list[MergeMethodParameter]:
        return [
            MergeMethodParameter("blend_width", "Blend Width", PERIODIC_BLEND_WIDTH_DEFAULT, minimum=PERIODIC_BLEND_WIDTH_MINIMUM, maximum=PERIODIC_BLEND_WIDTH_MAXIMUM, unit="norm"),
            MergeMethodParameter("frequency", "Frequency", PERIODIC_FREQUENCY_DEFAULT, minimum=PERIODIC_FREQUENCY_MINIMUM, maximum=PERIODIC_FREQUENCY_MAXIMUM),
            MergeMethodParameter("phase", "Phase", PERIODIC_PHASE_DEFAULT, minimum=PERIODIC_PHASE_MINIMUM, maximum=PERIODIC_PHASE_MAXIMUM, unit="deg"),
            MergeMethodParameter("amplitude", "Amplitude", PERIODIC_AMPLITUDE_DEFAULT, minimum=PERIODIC_AMPLITUDE_MINIMUM, maximum=PERIODIC_AMPLITUDE_MAXIMUM),
        ]

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, float],
    ) -> MergeFieldState:
        """Return an endpoint-preserving oscillatory field transition."""
        t = transition_coordinate(context, float(params.get("blend_width", PERIODIC_BLEND_WIDTH_DEFAULT)), 0.0)
        envelope = smoothstep(t)
        weight = _periodic_weight(t, envelope, params)
        return interpolated_merge_state(left, right, weight)


def _periodic_weight(t: np.ndarray, envelope: np.ndarray, params: Mapping[str, float]) -> np.ndarray:
    phase = np.radians(float(params.get("phase", PERIODIC_PHASE_DEFAULT)))
    frequency = float(params.get("frequency", PERIODIC_FREQUENCY_DEFAULT))
    amplitude = float(params.get("amplitude", PERIODIC_AMPLITUDE_DEFAULT))
    oscillation = np.sin((2.0 * np.pi * frequency * t) + phase)
    return clamp01(envelope + amplitude * envelope * (1.0 - envelope) * oscillation)
