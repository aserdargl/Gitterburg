from __future__ import annotations


VISIBLE_STRUCTURE_FAMILIES = ("tpms", "lattice", "porous")
VISIBLE_STRUCTURE_LABELS = ("TPMS", "Lattice", "Porous")
VISIBLE_REGION_FAMILIES = (
    ("solid", "Solid"),
    ("tpms", "TPMS"),
    ("lattice", "Lattice"),
    ("porous", "Porous"),
)
VISIBLE_INTERPHASE_LABELS = ("Blend", "Solid", *VISIBLE_STRUCTURE_LABELS)

