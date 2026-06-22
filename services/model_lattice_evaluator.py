from __future__ import annotations

from collections.abc import Callable

import numpy as np

from core.libraries import auxetic_library, lattice_library, tpms_library


LATTICE_FAMILY_AUXETIC = "auxetic"
LATTICE_FAMILY_LATTICE = "lattice"
LATTICE_FAMILY_TPMS = "tpms"

LatticeEvaluator = Callable[[str, np.ndarray, np.ndarray, np.ndarray], np.ndarray]


def resolve_lattice_evaluator(lattice_family: str | None) -> LatticeEvaluator:
    """Return the field evaluator for a lattice family."""
    if lattice_family == LATTICE_FAMILY_AUXETIC:
        return auxetic_library
    if lattice_family == LATTICE_FAMILY_LATTICE:
        return lattice_library
    return tpms_library

