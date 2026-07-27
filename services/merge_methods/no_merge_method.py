from __future__ import annotations

from typing import Mapping

import numpy as np

from .base_merge_method import BaseMergeMethod, MergeContext, MergeFieldState
from .no_merge_constants import (
    NO_MERGE_ACADEMIC_NOTE,
    NO_MERGE_DESCRIPTION,
    NO_MERGE_DISPLAY_NAME,
    NO_MERGE_EQUATION,
    NO_MERGE_KEY,
)


class NoMergeMethod(BaseMergeMethod):
    """Merge method that performs a hard boundary handoff."""

    key = NO_MERGE_KEY
    display_name = NO_MERGE_DISPLAY_NAME
    short_description = NO_MERGE_DESCRIPTION
    equation_text = NO_MERGE_EQUATION
    academic_note = NO_MERGE_ACADEMIC_NOTE
    domain = "Hard spatial handoff between sampled fields."
    exactness = "Piecewise sampled-field assignment."
    limitations = ("Intentionally discontinuous at the boundary.",)

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, float],
    ) -> MergeFieldState:
        """Return a piecewise field without interpolation or boolean merge."""
        use_right = context.coord >= float(context.boundary_position)
        raw = np.where(use_right, right.raw_field, left.raw_field)
        threshold = np.where(use_right, right.threshold, left.threshold)
        signed = np.where(use_right, right.as_signed(), left.as_signed())
        return MergeFieldState(
            name=right.name,
            family=right.family,
            raw_field=raw.astype(np.float32, copy=False),
            threshold=threshold.astype(np.float32, copy=False),
            signed_field=signed.astype(np.float32, copy=False),
            signed_field_authoritative=True,
        )
