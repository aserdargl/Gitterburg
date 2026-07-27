from __future__ import annotations

from typing import Any

import numpy as np

from services.model_grid_builder import ModelGrid
from services.tpms_morphology import (
    TPMS_PHASE_B,
    TPMS_SHEET,
    normalized_tpms_morphology,
    normalized_tpms_solid_phase,
)


def signed_tpms_field(
    field: np.ndarray,
    grid: ModelGrid,
    values: dict[str, Any],
    threshold: float,
    gap_threshold: float | None,
) -> np.ndarray:
    """Return the canonical signed TPMS morphology field on CPU."""
    morphology = normalized_tpms_morphology(values)
    phase = normalized_tpms_solid_phase(values)
    signed = _morphology_field(field, threshold, morphology, phase)
    if gap_threshold is not None:
        signed = np.maximum(signed, gap_threshold - np.abs(field))
    return np.maximum(signed, grid.boundary_field)


def _morphology_field(
    field: np.ndarray,
    threshold: float,
    morphology: str,
    phase: str,
) -> np.ndarray:
    if morphology == TPMS_SHEET:
        return np.abs(field) - threshold
    return threshold - field if phase == TPMS_PHASE_B else field - threshold

