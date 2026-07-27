from __future__ import annotations

from dataclasses import dataclass

from constants import TRUSS_LATTICE_LABEL


CAD_TPMS_MODE = "CAD TPMS"
CAD_LATTICE_MODE = "CAD Lattice"
CAD_POROUS_MODE = "CAD Porous"
CAD_AUXETIC_MODE = "CAD Auxetic"

CAD_STRUCTURE_MODES = (
    CAD_TPMS_MODE,
    CAD_LATTICE_MODE,
    CAD_POROUS_MODE,
    CAD_AUXETIC_MODE,
)
CAD_STRUCTURE_BOUNDARIES = ("Cuboid", "Cylindrical", "Spherical")
CAD_STRUCTURE_DEFAULT_CELL = 1
CAD_STRUCTURE_DEFAULT_DENSITY = 30
CAD_STRUCTURE_DEFAULT_LENGTH = 5
CAD_STRUCTURE_DEFAULT_MESH = 0.05
CAD_STRUCTURE_DEFAULT_RADIUS = 1
CAD_STRUCTURE_COMBO_WIDTH = 196


@dataclass(frozen=True)
class CadStructureMode:
    """Defines one simple CAD structure tab."""

    family: str
    title: str
    structure_label: str
    cell_label: str


CAD_STRUCTURE_MODE_DEFINITIONS = {
    CAD_TPMS_MODE: CadStructureMode("tpms", "TPMS", "TPMS", "Unit Cell Size"),
    CAD_LATTICE_MODE: CadStructureMode("lattice", TRUSS_LATTICE_LABEL, TRUSS_LATTICE_LABEL, "Unit Cell Size"),
    CAD_POROUS_MODE: CadStructureMode("porous", "Porous", "Porous Type", "Feature Size"),
    CAD_AUXETIC_MODE: CadStructureMode("auxetic", "Auxetic", "Auxetic", "Unit Cell Size"),
}


def cad_structure_mode_definition(mode: str) -> CadStructureMode:
    """Return the simple CAD structure definition for a mode."""
    return CAD_STRUCTURE_MODE_DEFINITIONS[mode]
