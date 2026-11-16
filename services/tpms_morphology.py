"""Shared TPMS morphology names and scalar-field operations."""

from __future__ import annotations

import numpy as np

TPMS_MORPHOLOGY_KEY = "tpms_morphology"
TPMS_SOLID_PHASE_KEY = "tpms_solid_phase"
TPMS_SURFACE = "Surface"
TPMS_SHEET = "Sheet"
TPMS_SOLID = "Solid"
TPMS_PHASE_A = "Phase A"
TPMS_PHASE_B = "Phase B"
TPMS_MORPHOLOGIES = (TPMS_SURFACE, TPMS_SHEET, TPMS_SOLID)
TPMS_SOLID_PHASES = (TPMS_PHASE_A, TPMS_PHASE_B)
DEFAULT_TPMS_MORPHOLOGY = TPMS_SHEET
DEFAULT_TPMS_SOLID_PHASE = TPMS_PHASE_A
SURFACE_ISO_LEVEL = 0.0
TPMS_ADDITIVE_SOLID_KEYS = (
    "boundary_layers_enabled",
    "sandwich_enabled",
    "wall_layers_enabled",
)
TPMS_PRESERVED_SHELL_KEY = "cad_preserve_shell_thickness"


def normalized_tpms_morphology(values: dict) -> str:
    """Return a supported TPMS morphology from generation values."""
    value = str(values.get(TPMS_MORPHOLOGY_KEY, DEFAULT_TPMS_MORPHOLOGY))
    return value if value in TPMS_MORPHOLOGIES else DEFAULT_TPMS_MORPHOLOGY


def normalized_tpms_solid_phase(values: dict) -> str:
    """Return a supported solid-network phase from generation values."""
    value = str(values.get(TPMS_SOLID_PHASE_KEY, DEFAULT_TPMS_SOLID_PHASE))
    return value if value in TPMS_SOLID_PHASES else DEFAULT_TPMS_SOLID_PHASE


def is_zero_thickness_tpms_surface(values: dict) -> bool:
    """Return whether values request a TPMS surface without added solids."""
    if normalized_tpms_morphology(values) != TPMS_SURFACE:
        return False
    if any(bool(values.get(key)) for key in TPMS_ADDITIVE_SOLID_KEYS):
        return False
    return float(values.get(TPMS_PRESERVED_SHELL_KEY, 0.0) or 0.0) <= 0.0


def morphology_signed_field(field: np.ndarray, threshold, morphology: str, phase: str) -> np.ndarray:
    """Build the signed field for Surface, Sheet, or Solid TPMS geometry."""
    raw = np.asarray(field, dtype=np.float32)
    if morphology == TPMS_SURFACE:
        return raw
    if morphology == TPMS_SOLID:
        return _solid_signed_field(raw, threshold, phase)
    return np.abs(raw) - threshold


def morphology_density_threshold(
    field: np.ndarray, mask: np.ndarray, density_pct: float, morphology: str, phase: str,
) -> float:
    """Return the morphology-specific threshold for a target solid fraction."""
    from core.tiled_generation_context import tiled_generation_state

    tiled = tiled_generation_state()
    if tiled is not None:
        return tiled.threshold(field, mask, density_pct, morphology, phase)
    if density_pct <= 0.0 or density_pct >= 100.0:
        raise ValueError("Relative density must be between 0 and 100.")
    if morphology == TPMS_SURFACE:
        return SURFACE_ISO_LEVEL
    values = np.abs(field[mask]) if morphology == TPMS_SHEET else field[mask]
    percentile = density_pct if phase == TPMS_PHASE_A else 100.0 - density_pct
    return _percentile_threshold(values, density_pct if morphology == TPMS_SHEET else percentile)


def _solid_signed_field(field: np.ndarray, threshold, phase: str) -> np.ndarray:
    if phase == TPMS_PHASE_B:
        return threshold - field
    return field - threshold


def _percentile_threshold(values: np.ndarray, percentile: float) -> float:
    finite = np.asarray(values, dtype=np.float32)
    if finite.size == 0:
        raise ValueError("Boundary mask contains no valid voxels.")
    index = _percentile_index(finite.size, percentile)
    return float(np.partition(finite, index)[index])


def _percentile_index(size: int, percentile: float) -> int:
    target = int(np.ceil((float(percentile) / 100.0) * size))
    return min(max(target - 1, 0), size - 1)
