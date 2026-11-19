from functools import partial

import numpy as np

from constants import TPMS_BATWING_NAME, TPMS_C_I2_Y_NAME, TPMS_MANTA_NAME


# Symmetric cosine coefficients fitted to Brakke's Surface Evolver models
# batwingadj.fe and mantaadj.fe (https://kenbrakke.com/evolver/examples/periodic/periodic.html).
# The basis uses the distinct permutations of (001), (111), (012), (003),
# (122), (113), and (023). Coefficients are normalized to the (111) term.
BATWING_COEFFICIENTS = (-0.0069, 1.0, -0.0209, 0.0130, -0.0077, 0.0422, -0.0296)
MANTA_COEFFICIENTS = (-0.0641, 1.0, -0.2492, 0.0218, 0.0979, 0.0466, 0.0145)


def _cubic_fourier_field(coefficients, x, y, z):
    cx, cy, cz = np.cos(x), np.cos(y), np.cos(z)
    c2x, c2y, c2z = np.cos(2 * x), np.cos(2 * y), np.cos(2 * z)
    c3x, c3y, c3z = np.cos(3 * x), np.cos(3 * y), np.cos(3 * z)
    a, b, c, d, e, f, g = coefficients
    return (
        a * (cx + cy + cz)
        + b * cx * cy * cz
        + c * (cx * (c2y + c2z) + cy * (c2x + c2z) + cz * (c2x + c2y))
        + d * (c3x + c3y + c3z)
        + e * (cx * c2y * c2z + cy * c2x * c2z + cz * c2x * c2y)
        + f * (c3x * cy * cz + c3y * cx * cz + c3z * cx * cy)
        + g * (c3x * (c2y + c2z) + c3y * (c2x + c2z) + c3z * (c2x + c2y))
    )


def _cubic_fourier_equation(coefficients):
    a, b, c, d, e, f, g = coefficients
    return (
        f"{a}*(cos(X) + cos(Y) + cos(Z)) "
        f"{b:+g}*cos(X)*cos(Y)*cos(Z) "
        f"{c:+g}*(cos(X)*(cos(2*Y) + cos(2*Z)) + cos(Y)*(cos(2*X) + cos(2*Z)) + cos(Z)*(cos(2*X) + cos(2*Y))) "
        f"{d:+g}*(cos(3*X) + cos(3*Y) + cos(3*Z)) "
        f"{e:+g}*(cos(X)*cos(2*Y)*cos(2*Z) + cos(Y)*cos(2*X)*cos(2*Z) + cos(Z)*cos(2*X)*cos(2*Y)) "
        f"{f:+g}*(cos(3*X)*cos(Y)*cos(Z) + cos(3*Y)*cos(X)*cos(Z) + cos(3*Z)*cos(X)*cos(Y)) "
        f"{g:+g}*(cos(3*X)*(cos(2*Y) + cos(2*Z)) + cos(3*Y)*(cos(2*X) + cos(2*Z)) + cos(3*Z)*(cos(2*X) + cos(2*Y)))"
    )


# Michielsen and Kole, Phys. Rev. B 68, 115107 (2003), Table IV.
# https://arxiv.org/pdf/cond-mat/0301392#page=14
def _c_i2_y_field(x, y, z):
    c2x, c2y, c2z = np.cos(2 * x), np.cos(2 * y), np.cos(2 * z)
    return (
        2 * (
            np.sin(2 * x) * np.cos(y) * np.sin(z)
            + np.sin(x) * np.sin(2 * y) * np.cos(z)
            + np.cos(x) * np.sin(y) * np.sin(2 * z)
        )
        + c2x * c2y + c2y * c2z + c2x * c2z
    )


NODAL_TPMS_FUNCTIONS = {
    TPMS_BATWING_NAME: partial(_cubic_fourier_field, BATWING_COEFFICIENTS),
    TPMS_MANTA_NAME: partial(_cubic_fourier_field, MANTA_COEFFICIENTS),
    TPMS_C_I2_Y_NAME: _c_i2_y_field,
}

NODAL_TPMS_EQUATIONS = {
    TPMS_BATWING_NAME: _cubic_fourier_equation(BATWING_COEFFICIENTS),
    TPMS_MANTA_NAME: _cubic_fourier_equation(MANTA_COEFFICIENTS),
    TPMS_C_I2_Y_NAME: (
        "2*(sin(2*X)*cos(Y)*sin(Z) + sin(X)*sin(2*Y)*cos(Z) + cos(X)*sin(Y)*sin(2*Z))"
        " + cos(2*X)*cos(2*Y) + cos(2*Y)*cos(2*Z) + cos(2*X)*cos(2*Z)"
    ),
}
