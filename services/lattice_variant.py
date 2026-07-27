"""Convert lattice distance fields into Strut or finite-wall Sheet fields."""

from __future__ import annotations

import numpy as np

from services.lattice_variant_constants import (
    DEFAULT_LATTICE_VARIANT,
    LATTICE_SHEET_REFERENCE_QUANTILE,
    LATTICE_VARIANT_SHEET,
    LATTICE_VARIANTS,
)


def normalized_lattice_variant(value: object) -> str:
    """Return a supported lattice form, defaulting safely to Strut."""
    text = str(value or DEFAULT_LATTICE_VARIANT).strip().title()
    return text if text in LATTICE_VARIANTS else DEFAULT_LATTICE_VARIANT


def apply_lattice_variant(field: np.ndarray, value: object) -> np.ndarray:
    """Return a solid-strut field or a finite-wall shell around its graph."""
    source = np.asarray(field, dtype=np.float32)
    if normalized_lattice_variant(value) != LATTICE_VARIANT_SHEET:
        return source
    reference = lattice_sheet_reference_distance(source)
    return np.abs(source - reference).astype(np.float32, copy=False)


def lattice_sheet_reference_distance(field: np.ndarray) -> float:
    """Return the canonical finite-wall reference distance."""
    finite = field[np.isfinite(field)]
    if finite.size == 0:
        return 0.0
    return float(np.quantile(finite, LATTICE_SHEET_REFERENCE_QUANTILE))
