from __future__ import annotations

COMMON_DEFINITION_LINES = (
    "Field: F(X,Y,Z) is sampled in phase space after the selected coordinate and cell-size transforms.",
    "Solid rule: density or thickness controls the iso-threshold used to extract the printable solid.",
    "Mesh spacing: smaller values sample the field more finely and increase generation cost.",
)

MODE_DEFINITION_LINES = {
    "Normal": (
        "Relative Density: target solid fraction used to resolve the field threshold.",
        "Unit Cell Size: physical period mapped to one implicit cell in millimeters.",
    ),
    "Anisotropic": (
        "Relative Density: target solid fraction shared by the anisotropic field.",
        "Cell Size X/Y/Z: independent physical periods that stretch the same generator per axis.",
    ),
    "Graded": (
        "Start/End Cell Size: local unit-cell period changes across the selected direction.",
        "Unit Cell mode: count inputs are converted to local cell size from sample length.",
        "Relative Density: target solid fraction retained while the cell pitch changes.",
    ),
    "Shift": (
        "Shift Axis: direction used as the shear-driving coordinate.",
        "Shift Angle: converted to k = tan(theta) for the field-space shear.",
        "Relative Density and Unit Cell Size keep the same threshold and period meaning as Normal mode.",
    ),
    "Hierarchic": (
        "Primary/Secondary Cell Size: sets the scale ratio between nested fields.",
        "Blend Strength: beta controls how much the secondary field modulates the primary field.",
        "Relative Density: target solid fraction after the combined field is evaluated.",
    ),
    "Auxetic": (
        "Re-entrant Angle: controls the rib geometry of the periodic auxetic cell.",
        "Relative Density and Unit Cell Size set threshold and physical period for the generated cell.",
    ),
}


def mode_definition_note(mode: str) -> str:
    """Return shared explanatory notes for a single-structure mode."""
    lines = MODE_DEFINITION_LINES.get(mode)
    if lines is None:
        return ""
    return "\n".join(("Parameter definitions", *COMMON_DEFINITION_LINES, *lines))

