from __future__ import annotations

from constants import TRUSS_LATTICE_LABEL

VISIBLE_STRUCTURE_FAMILIES = ("tpms", "lattice", "porous", "auxetic")
VISIBLE_STRUCTURE_LABELS = ("TPMS", TRUSS_LATTICE_LABEL, "Porous", "Auxetic")
VISIBLE_REGION_FAMILIES = (
    ("solid", "Solid"),
    ("tpms", "TPMS"),
    ("lattice", TRUSS_LATTICE_LABEL),
    ("porous", "Porous"),
    ("auxetic", "Auxetic"),
)
VISIBLE_INTERPHASE_LABELS = ("Blend", "Solid", *VISIBLE_STRUCTURE_LABELS)
