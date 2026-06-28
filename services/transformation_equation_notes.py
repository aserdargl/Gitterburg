"""Central equation notes for lattice transformations shown in the UI."""

MODE_EQUATION_NOTES = {
    "Gradient": (
        "Gradient (Density / Cell-Pitch Grading)\n"
        "Normalized position: s = (q - q_min) / (q_max - q_min).\n"
        "Density mode: T(s) = T(rho_start) + [T(rho_end) - T(rho_start)] s; "
        "multiple active directions are averaged.\n"
        "Cell-pitch mode: a(s) = a_start + (a_end - a_start)s, where a = L / N "
        "when the input is a unit-cell count."
    ),
    "Graded": (
        "Cell Size Grading\n"
        "For each axis i: a_i(s_i) = a_i,start + (a_i,end - a_i,start)s_i, "
        "with s_i = x_i / L_i. Unit-cell-count input is converted by a_i = L_i / N_i.\n"
        "The implicit field is sampled on this variable-cell grid, producing a continuous change in local cell size."
    ),
    "Anisotropic": (
        "Anisotropic Cell Scaling\n"
        "Scaled coordinates use X = 2*pi*x/a_x, Y = 2*pi*y/a_y, Z = 2*pi*z/a_z.\n"
        "Independent cell sizes a_x, a_y, and a_z stretch or compress the architecture along each axis."
    ),
    "Shift": (
        "Shift (Shear Transformation)\n"
        "k = tan(theta). For a Z shift, F_shift(X,Y,Z) = F(X + kZ, Y + kZ, Z); "
        "the X and Y variants apply the same rule along their selected axis."
    ),
    "Hierarchic": (
        "Hierarchic Field Combination\n"
        "r = a_primary / a_secondary; F_secondary is evaluated at (rX, rY, rZ).\n"
        "F_h = (1 - beta)F_primary + beta[F_primary sign(F_secondary)], "
        "where beta is Blend Strength."
    ),
}

TWIST_FIELD_NOTE = (
    "Twist (Field-Space Coordinate Transformation)\n"
    "The local rotation is theta(s) = theta_max s, where s is normalized axial position. "
    "The relevant coordinate pair is rotated by [u'; v'] = "
    "[cos(theta)u - sin(theta)v; sin(theta)u + cos(theta)v] before field evaluation."
)

TWIST_MESH_NOTE = (
    "Generated Twist (Post-Mesh Coordinate Transformation)\n"
    "After iso-surface extraction, each vertex uses the same progressive rotation "
    "theta(s) = theta_max s. This deforms the realized mesh without redefining its implicit field."
)


def mode_equation_note(mode: str) -> str:
    """Return the centralized mathematical note for a generation mode."""
    return MODE_EQUATION_NOTES.get(mode, "")


def twist_equation_note(field_enabled: bool, mesh_enabled: bool) -> str:
    """Return mathematical notes for the enabled twist stages."""
    notes = []
    if field_enabled:
        notes.append(TWIST_FIELD_NOTE)
    if mesh_enabled:
        notes.append(TWIST_MESH_NOTE)
    return "\n\n".join(notes)

