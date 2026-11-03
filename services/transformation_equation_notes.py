"""Central equation notes for lattice transformations shown in the UI."""

MODE_EQUATION_NOTES = {
    "Gradient": (
        "Gradient (Density / Cell-Pitch Grading)\n"
        "Normalized position: s = (q - q_min) / (q_max - q_min).\n"
        "Density mode: T(s) uses Start-Middle-End piecewise interpolation at s=0.5; "
        "an automatic Middle preserves legacy Start-End interpolation; "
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

TWIST_FIELD_HEADER = (
    "Twist (Field-Space Coordinate Transformation)\n"
)

TWIST_MESH_HEADER = (
    "Generated Twist (Post-Mesh Coordinate Transformation)\n"
    "After iso-surface extraction, every vertex uses the selected coordinate-space rotation. "
)

TWIST_ROTATION_NOTE = (
    "The rotated pair follows [u'; v'] = "
    "[cos(theta)u - sin(theta)v; sin(theta)u + cos(theta)v] before field evaluation."
)

TWIST_SYSTEM_NOTES = {
    "cartesian": (
        "Each enabled Cartesian component uses theta_i = theta_i,max(q_i/L_i) "
        "and rotates the coordinate pair perpendicular to axis i."
    ),
    "cylindrical": (
        "Azimuth is rotated by theta = theta_r(r/r_max) + theta_z(z/L_z) "
        "+ theta_phi((phi+pi)/(2pi))."
    ),
    "spherical": (
        "Azimuth is rotated by theta = theta_r(r/r_max) + theta_polar(polar/pi) "
        "+ theta_azimuth((azimuth+pi)/(2pi))."
    ),
}


def mode_equation_note(mode: str) -> str:
    """Return the centralized mathematical note for a generation mode."""
    return MODE_EQUATION_NOTES.get(mode, "")


def twist_equation_note(field_enabled: bool, mesh_enabled: bool, system: str = "cartesian") -> str:
    """Return mathematical notes for the enabled twist stages."""
    semantics = TWIST_SYSTEM_NOTES.get(system, TWIST_SYSTEM_NOTES["cartesian"])
    notes: list[str] = []
    if field_enabled:
        notes.append(f"{TWIST_FIELD_HEADER}{semantics} {TWIST_ROTATION_NOTE}")
    if mesh_enabled:
        notes.append(f"{TWIST_MESH_HEADER}{semantics} This deforms the realized mesh.")
    return "\n\n".join(notes)
