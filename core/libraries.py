from __future__ import annotations

import ast
import re
from typing import Callable

import numpy as np

from constants import EXPERIMENTAL_REFERENCE_SUFFIX
# NOTE: Numba @vectorize was benchmarked against NumPy's SVML-backed trig ufuncs
# and found to be consistently 30-70 % slower across all practical grid sizes
# (30^3 – 160^3 elements).  The JIT path is therefore disabled; jit_kernels.py
# is retained for future experimentation with @njit(parallel=True) approaches.

# Academic/source notes for the implicit libraries below:
# - TPMS P, D, Gyroid, I-WP, FRD and related forms are kept as nodal/level-set
#   approximations commonly used in computational lattice design. See Schoen,
#   "Infinite periodic minimal surfaces without self-intersections", NASA TN
#   D-5541, 1970, and modern TPMS reviews for the geometric surface families.
# - Schwarz P/D/H naming follows the classical Schwarz triply periodic minimal
#   surfaces. Some closed-form expressions here are engineering nodal
#   approximations rather than exact Weierstrass parametrizations.
# - BCC/FCC/Cubic strut distance fields are internal analytical distance-field
#   constructions for periodic strut centerline families; source verification is
#   still needed for the exact implementation constants.
# - Auxetic equations below are procedural implicit approximations inspired by
#   re-entrant/chiral auxetic motifs. They are marked as source-needed until
#   each expression is tied to a specific paper or derivation.
SOURCE_NEEDED_MARKER = "[SOURCE NEEDED]"

# TPMS implicit-surface functions mapped by display name.
TPMS_FUNCTIONS: dict[str, Callable[[np.ndarray, np.ndarray, np.ndarray], np.ndarray]] = {
    "Gyroid": lambda x, y, z: (
        np.sin(x) * np.cos(y) + np.sin(y) * np.cos(z) + np.sin(z) * np.cos(x)
    ),
    "Schwarz P": lambda x, y, z: np.cos(x) + np.cos(y) + np.cos(z),
    "Schwarz D": lambda x, y, z: (
        np.cos(x) * np.cos(y) * np.cos(z) - np.sin(x) * np.sin(y) * np.sin(z)
    ),
    "Diamond": lambda x, y, z: (
        np.sin(x) * np.sin(y) * np.sin(z)
        + np.sin(x) * np.cos(y) * np.cos(z)
        + np.cos(x) * np.sin(y) * np.cos(z)
        + np.cos(x) * np.cos(y) * np.sin(z)
    ),
    "Neovius": lambda x, y, z: (
        3 * (np.cos(x) + np.cos(y) + np.cos(z))
        + 4 * np.cos(x) * np.cos(y) * np.cos(z)
    ),
    "Lidinoid": lambda x, y, z: (
        np.sin(x) * np.sin(2 * y) * np.cos(z)
        + np.sin(2 * x) * np.cos(y) * np.sin(z)
        + np.cos(x) * np.sin(y) * np.sin(2 * z)
        - np.cos(2 * x) * np.cos(2 * y)
        - np.cos(2 * x) * np.cos(2 * z)
        - np.cos(2 * y) * np.cos(2 * z)
        + 0.3
    ),
    "IWP": lambda x, y, z: (
        2 * (np.cos(x) * np.cos(y) + np.cos(y) * np.cos(z) + np.cos(z) * np.cos(x))
        - (np.cos(2 * x) + np.cos(2 * y) + np.cos(2 * z))
    ),
    "FRD": lambda x, y, z: (
        4 * np.cos(x) * np.cos(y) * np.cos(z) - (
            np.cos(2 * x) * np.cos(2 * y)
            + np.cos(2 * y) * np.cos(2 * z)
            + np.cos(2 * z) * np.cos(2 * x)
        )
    ),
    "PMY": lambda x, y, z: (
        2 * np.cos(x) * np.cos(y) * np.cos(z)
        + np.sin(2 * x) * np.sin(y)
        + np.sin(2 * y) * np.sin(z)
        + np.sin(2 * z) * np.sin(x)
    ),
    "Fischer Koch S": lambda x, y, z: (
        np.cos(2 * x) * np.sin(y) * np.cos(z)
        + np.cos(x) * np.cos(2 * y) * np.sin(z)
        + np.sin(x) * np.cos(y) * np.cos(2 * z)
    ),
    "Fischer Koch Y": lambda x, y, z: (
        np.cos(x) * np.cos(y) * np.cos(z)
        + np.sin(x) * np.sin(y) * np.sin(z)
        + np.sin(2 * x) * np.sin(y)
        + np.cos(x) * np.sin(2 * y)
        + np.sin(x) * np.sin(2 * z)
        + np.sin(2 * x) * np.cos(z)
        + np.sin(2 * y) * np.sin(z)
        + np.cos(y) * np.sin(2 * z)
    ),
    "Split P": lambda x, y, z: (
        1.1 * (
            np.sin(2 * x) * np.cos(y) * np.sin(z)
            + np.sin(2 * y) * np.cos(z) * np.sin(x)
            + np.sin(2 * z) * np.cos(x) * np.sin(y)
        ) - 0.2 * (
            np.cos(2 * x) * np.cos(2 * y)
            + np.cos(2 * y) * np.cos(2 * z)
            + np.cos(2 * z) * np.cos(2 * x)
        ) - 0.4 * (np.cos(2 * x) + np.cos(2 * y) + np.cos(2 * z))
    ),
    "Tubular P": lambda x, y, z: (
        np.cos(x) + np.cos(y) + np.cos(z) - 0.5 * (
            np.cos(x) * np.cos(y)
            + np.cos(y) * np.cos(z)
            + np.cos(z) * np.cos(x)
        )
    ),
    "Tubular G": lambda x, y, z: (
        np.sin(x) * np.cos(y)
        + np.sin(y) * np.cos(z)
        + np.sin(z) * np.cos(x)
        - 0.2 * (np.cos(2 * x) + np.cos(2 * y) + np.cos(2 * z))
    ),
    "Schwarz CLP": lambda x, y, z: (
        np.sin(x) * np.cos(y)
        + np.sin(y) * np.cos(z)
        + np.sin(z) * np.cos(x)
        + 0.3 * (
            np.cos(2 * x) * np.cos(2 * y)
            + np.cos(2 * y) * np.cos(2 * z)
            + np.cos(2 * z) * np.cos(2 * x)
        )
    ),
    "BCC": lambda x, y, z: (
        np.cos(x) + np.cos(y) + np.cos(z) + 2 * np.cos(x) * np.cos(y) * np.cos(z)
    ),
    "Lonsdaleite": lambda x, y, z: (
        np.cos(x) * np.cos(y)
        + np.cos(y) * np.cos(z)
        + np.cos(z) * np.cos(x)
        + 0.5 * (np.cos(x) + np.cos(y) + np.cos(z))
    ),
    "Octo": lambda x, y, z: (
        4 * (np.cos(x) * np.cos(y) + np.cos(y) * np.cos(z) + np.cos(z) * np.cos(x))
        - 3 * np.cos(x) * np.cos(y) * np.cos(z)
    ),
    "Schwarz H": lambda x, y, z: (
        np.cos(x) + np.cos(y) + np.cos(z)
        + np.cos(x) * np.cos(y) + np.cos(y) * np.cos(z) + np.cos(z) * np.cos(x)
    ),
    "KP Minimal": lambda x, y, z: (
        0.5 * (np.cos(x) + np.cos(y) + np.cos(z))
        + np.cos(x) * np.cos(y) * np.cos(z)
    ),
}

TPMS_FUNCTIONS["Schoen IWP"] = TPMS_FUNCTIONS["IWP"]

TPMS_EQUATIONS: dict[str, str] = {
    "Gyroid": "sin(X)*cos(Y) + sin(Y)*cos(Z) + sin(Z)*cos(X)",
    "Schwarz P": "cos(X) + cos(Y) + cos(Z)",
    "Schwarz D": "cos(X)*cos(Y)*cos(Z) - sin(X)*sin(Y)*sin(Z)",
    "Diamond": "sin(X)*sin(Y)*sin(Z) + sin(X)*cos(Y)*cos(Z) + cos(X)*sin(Y)*cos(Z) + cos(X)*cos(Y)*sin(Z)",
    "Neovius": "3*(cos(X) + cos(Y) + cos(Z)) + 4*cos(X)*cos(Y)*cos(Z)",
    "Lidinoid": "sin(X)*sin(2*Y)*cos(Z) + sin(2*X)*cos(Y)*sin(Z) + cos(X)*sin(Y)*sin(2*Z) - cos(2*X)*cos(2*Y) - cos(2*X)*cos(2*Z) - cos(2*Y)*cos(2*Z) + 0.3",
    "IWP": "2*(cos(X)*cos(Y) + cos(Y)*cos(Z) + cos(Z)*cos(X)) - (cos(2*X) + cos(2*Y) + cos(2*Z))",
    "FRD": "4*cos(X)*cos(Y)*cos(Z) - (cos(2*X)*cos(2*Y) + cos(2*Y)*cos(2*Z) + cos(2*Z)*cos(2*X))",
    "PMY": "2*cos(X)*cos(Y)*cos(Z) + sin(2*X)*sin(Y) + sin(2*Y)*sin(Z) + sin(2*Z)*sin(X)",
    "Fischer Koch S": "cos(2*X)*sin(Y)*cos(Z) + cos(X)*cos(2*Y)*sin(Z) + sin(X)*cos(Y)*cos(2*Z)",
    "Fischer Koch Y": "sin(X)*sin(Y)*sin(Z) + cos(X)*cos(Y)*cos(Z) + sin(2*X)*sin(Y) + cos(X)*sin(2*Y) + sin(X)*sin(2*Z) + sin(2*X)*cos(Z) + sin(2*Y)*sin(Z) + cos(Y)*sin(2*Z)",
    "Split P": "-0.2*(cos(2*X)*cos(2*Y) + cos(2*X)*cos(2*Z) + cos(2*Y)*cos(2*Z)) - 0.4*(cos(2*X) + cos(2*Y) + cos(2*Z)) + 1.1*(sin(X)*sin(2*Y)*cos(Z) + sin(2*X)*cos(Y)*sin(Z) + cos(X)*sin(Y)*sin(2*Z))",
    "Tubular P": "cos(X) + cos(Y) + cos(Z) - 0.5*(cos(X)*cos(Y) + cos(Y)*cos(Z) + cos(Z)*cos(X))",
    "Tubular G": "sin(X)*cos(Y) + sin(Y)*cos(Z) + sin(Z)*cos(X) - 0.2*(cos(2*X) + cos(2*Y) + cos(2*Z))",
    "Schwarz CLP": "sin(X)*cos(Y) + sin(Y)*cos(Z) + sin(Z)*cos(X) + 0.3*(cos(2*X)*cos(2*Y) + cos(2*Y)*cos(2*Z) + cos(2*Z)*cos(2*X))",
    "Schoen IWP": "2*(cos(X)*cos(Y) + cos(Y)*cos(Z) + cos(Z)*cos(X)) - (cos(2*X) + cos(2*Y) + cos(2*Z))",
    "BCC": "cos(X) + cos(Y) + cos(Z) + 2*cos(X)*cos(Y)*cos(Z)",
    "Lonsdaleite": "cos(X)*cos(Y) + cos(Y)*cos(Z) + cos(Z)*cos(X) + 0.5*(cos(X) + cos(Y) + cos(Z))",
    "Octo": "4*(cos(X)*cos(Y) + cos(Y)*cos(Z) + cos(Z)*cos(X)) - 3*cos(X)*cos(Y)*cos(Z)",
    "Schwarz H": "cos(X) + cos(Y) + cos(Z) + cos(X)*cos(Y) + cos(Y)*cos(Z) + cos(Z)*cos(X)",
    "KP Minimal": "0.5*(cos(X) + cos(Y) + cos(Z)) + cos(X)*cos(Y)*cos(Z)",
}

# The auxetic implicit fields below are procedural design motifs. They should
# not be presented as validated literature equations until each coefficient set
# is checked against a primary source. Source status: [SOURCE NEEDED].
AUXETIC_FUNCTIONS: dict[str, Callable[[np.ndarray, np.ndarray, np.ndarray], np.ndarray]] = {
    "ReEntrant": lambda x, y, z: (
        np.cos(x) + np.cos(y) + 0.55 * np.cos(z) - 0.65 * np.sin(x) * np.sin(y)
    ),
    "Bowtie": lambda x, y, z: (
        np.cos(x) * np.cos(y) - 0.45 * (np.sin(2 * x) + np.sin(2 * y)) + 0.35 * np.cos(z)
    ),
    "Chiral": lambda x, y, z: (
        np.sin(x) * np.cos(y) - np.sin(y) * np.cos(x) + 0.45 * np.cos(z)
        + 0.25 * np.sin(x + y + z)
    ),
    "Arrowhead": lambda x, y, z: (
        0.9 * np.cos(x)
        + 0.9 * np.cos(y)
        - 0.65 * np.sin(x + y)
        + 0.25 * np.cos(2 * z)
    ),
    "Double Arrow": lambda x, y, z: (
        0.7 * (np.cos(x) + np.cos(y))
        - 0.55 * (np.sin(2 * x) * np.sin(y) + np.sin(2 * y) * np.sin(x))
        + 0.3 * np.cos(z)
    ),
    "Star ReEntrant": lambda x, y, z: (
        np.cos(x) + np.cos(y)
        - 0.4 * np.cos(x + y)
        - 0.35 * np.cos(x - y)
        + 0.25 * np.cos(2 * z)
    ),
    "Rotating Square": lambda x, y, z: (
        np.cos(x) * np.cos(y)
        - 0.55 * np.sin(x) * np.sin(y)
        + 0.25 * np.cos(2 * z)
    ),
    "Rotating Triangle": lambda x, y, z: (
        np.cos(x)
        + np.cos(y)
        + np.cos(x + y)
        - 0.75 * np.sin(x - y)
        + 0.2 * np.cos(z)
    ),
    "HexaChiral": lambda x, y, z: (
        np.sin(x) * np.cos(y)
        + np.sin(y) * np.cos(x + y)
        + 0.45 * np.cos(z)
        + 0.18 * np.sin(2 * x - y)
    ),
    "TriChiral": lambda x, y, z: (
        np.sin(x)
        + np.sin(y)
        + np.sin(x + y)
        + 0.4 * np.cos(z)
        - 0.35 * np.cos(x - y)
    ),
    "Anti TriChiral": lambda x, y, z: (
        np.sin(x) * np.cos(y)
        - np.sin(y) * np.cos(x + y)
        + 0.4 * np.cos(z)
        - 0.25 * np.sin(x + 2 * y)
    ),
    "Anti TetraChiral": lambda x, y, z: (
        np.sin(x) * np.cos(y)
        - np.sin(y) * np.cos(x)
        + 0.35 * (np.cos(2 * x) - np.cos(2 * y))
        + 0.35 * np.cos(z)
    ),
    "Missing Rib": lambda x, y, z: (
        np.cos(x) * np.cos(y)
        - 0.35 * np.sin(2 * x)
        + 0.35 * np.sin(2 * y)
        + 0.28 * np.cos(z)
    ),
    "Sinusoidal Ligaments": lambda x, y, z: (
        np.sin(x + 0.65 * np.sin(y))
        + np.sin(y + 0.65 * np.sin(x))
        + 0.35 * np.cos(z)
    ),
}

AUXETIC_EQUATIONS: dict[str, str] = {
    "ReEntrant": "cos(X) + cos(Y) + 0.55*cos(Z) - 0.65*sin(X)*sin(Y)",
    "Bowtie": "cos(X)*cos(Y) - 0.45*(sin(2*X) + sin(2*Y)) + 0.35*cos(Z)",
    "Chiral": "sin(X)*cos(Y) - sin(Y)*cos(X) + 0.45*cos(Z) + 0.25*sin(X + Y + Z)",
    "Arrowhead": "0.9*cos(X) + 0.9*cos(Y) - 0.65*sin(X + Y) + 0.25*cos(2*Z)",
    "Double Arrow": "0.7*(cos(X) + cos(Y)) - 0.55*(sin(2*X)*sin(Y) + sin(2*Y)*sin(X)) + 0.3*cos(Z)",
    "Star ReEntrant": "cos(X) + cos(Y) - 0.4*cos(X + Y) - 0.35*cos(X - Y) + 0.25*cos(2*Z)",
    "Rotating Square": "cos(X)*cos(Y) - 0.55*sin(X)*sin(Y) + 0.25*cos(2*Z)",
    "Rotating Triangle": "cos(X) + cos(Y) + cos(X + Y) - 0.75*sin(X - Y) + 0.2*cos(Z)",
    "HexaChiral": "sin(X)*cos(Y) + sin(Y)*cos(X + Y) + 0.45*cos(Z) + 0.18*sin(2*X - Y)",
    "TriChiral": "sin(X) + sin(Y) + sin(X + Y) + 0.4*cos(Z) - 0.35*cos(X - Y)",
    "Anti TriChiral": "sin(X)*cos(Y) - sin(Y)*cos(X + Y) + 0.4*cos(Z) - 0.25*sin(X + 2*Y)",
    "Anti TetraChiral": "sin(X)*cos(Y) - sin(Y)*cos(X) + 0.35*(cos(2*X) - cos(2*Y)) + 0.35*cos(Z)",
    "Missing Rib": "cos(X)*cos(Y) - 0.35*sin(2*X) + 0.35*sin(2*Y) + 0.28*cos(Z)",
    "Sinusoidal Ligaments": "sin(X + 0.65*sin(Y)) + sin(Y + 0.65*sin(X)) + 0.35*cos(Z)",
}


def _pw(v: np.ndarray) -> np.ndarray:
    """Wrap values to (−π, π] for periodic strut-distance calculations."""
    return np.mod(v + np.pi, 2 * np.pi) - np.pi


def _bcc_strut_distance(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Minimum distance from each point to the nearest BCC strut centerline.

    Derives from the exact analytical formula for 4 ⟨111⟩ strut families.
    Field is positive everywhere; isosurface at radius r gives solid cylinders.
    Reference status: [SOURCE NEEDED] for the closed-form periodic distance
    expression used here.
    """
    xc, yc, zc = x - np.pi, y - np.pi, z - np.pi

    def _d2(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        aw, bw = _pw(a), _pw(b)
        return 2.0 * (aw * aw - aw * bw + bw * bw) / 3.0

    return np.sqrt(np.minimum(
        np.minimum(_d2(xc - yc, xc - zc), _d2(xc + yc, xc + zc)),
        np.minimum(_d2(xc + yc, xc - zc), _d2(xc - yc, xc + zc)),
    ))


# Reference status: [SOURCE NEEDED] for the FCC periodic distance expression.
def _fcc_strut_distance(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Minimum distance from each point to the nearest FCC strut centerline.

    6 ⟨110⟩ strut families with orthonormal perpendicular planes.
    """
    def _d2(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        return _pw(a) ** 2 / 2.0 + _pw(b) ** 2

    return np.sqrt(np.minimum(
        np.minimum(
            np.minimum(_d2(x - y, z), _d2(x + y, z)),
            np.minimum(_d2(x - z, y), _d2(x + z, y)),
        ),
        np.minimum(_d2(y - z, x), _d2(y + z, x)),
    ))


# Reference status: direct geometric construction; source still useful for validation.
def _cubic_strut_distance(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Minimum distance from each point to the nearest Simple Cubic strut centerline.

    3 ⟨100⟩ strut families (x, y, z axes).
    """
    def _d2(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        return _pw(a) ** 2 + _pw(b) ** 2

    return np.sqrt(np.minimum(
        np.minimum(_d2(y, z), _d2(x, z)),
        _d2(x, y),
    ))


LATTICE_FUNCTIONS: dict[str, Callable[[np.ndarray, np.ndarray, np.ndarray], np.ndarray]] = {
    "BCC": lambda x, y, z: (
        np.cos(x) + np.cos(y) + np.cos(z) + 2 * np.cos(x) * np.cos(y) * np.cos(z)
    ),
    "FCC": lambda x, y, z: (
        np.cos(x) * np.cos(y) + np.cos(y) * np.cos(z) + np.cos(z) * np.cos(x)
    ),
    "Octet Truss": lambda x, y, z: (
        4 * (np.cos(x) * np.cos(y) + np.cos(y) * np.cos(z) + np.cos(z) * np.cos(x))
        - 3 * np.cos(x) * np.cos(y) * np.cos(z)
    ),
    "Cubic": lambda x, y, z: np.cos(x) + np.cos(y) + np.cos(z),
    "Diamond Lattice": lambda x, y, z: (
        np.sin(x) * np.sin(y) * np.sin(z)
        + np.sin(x) * np.cos(y) * np.cos(z)
        + np.cos(x) * np.sin(y) * np.cos(z)
        + np.cos(x) * np.cos(y) * np.sin(z)
    ),
    "Kelvin": lambda x, y, z: (
        np.cos(x) + np.cos(y) + np.cos(z)
        + np.cos(x) * np.cos(y) + np.cos(y) * np.cos(z) + np.cos(z) * np.cos(x)
    ),
    "Primitive": lambda x, y, z: np.cos(x) + np.cos(y) + np.cos(z),
    # ── Sheet variants (explicit naming) ────────────────────────────────────
    "BCC (Sheet)": lambda x, y, z: (
        np.cos(x) + np.cos(y) + np.cos(z) + 2 * np.cos(x) * np.cos(y) * np.cos(z)
    ),
    "FCC (Sheet)": lambda x, y, z: (
        np.cos(x) * np.cos(y) + np.cos(y) * np.cos(z) + np.cos(z) * np.cos(x)
    ),
    "Octet Truss (Sheet)": lambda x, y, z: (
        4 * (np.cos(x) * np.cos(y) + np.cos(y) * np.cos(z) + np.cos(z) * np.cos(x))
        - 3 * np.cos(x) * np.cos(y) * np.cos(z)
    ),
    "Cubic (Sheet)": lambda x, y, z: np.cos(x) + np.cos(y) + np.cos(z),
    # ── Strut variants (distance-field based) ───────────────────────────────
    "BCC (Strut)": _bcc_strut_distance,
    "FCC (Strut)": _fcc_strut_distance,
    "Octet Truss (Strut)": lambda x, y, z: np.minimum(
        _bcc_strut_distance(x, y, z), _fcc_strut_distance(x, y, z)
    ),
    "Cubic (Strut)": _cubic_strut_distance,
}

LATTICE_EQUATIONS: dict[str, str] = {
    "BCC": "cos(X) + cos(Y) + cos(Z) + 2*cos(X)*cos(Y)*cos(Z)",
    "FCC": "cos(X)*cos(Y) + cos(Y)*cos(Z) + cos(Z)*cos(X)",
    "Octet Truss": "4*(cos(X)*cos(Y) + cos(Y)*cos(Z) + cos(Z)*cos(X)) - 3*cos(X)*cos(Y)*cos(Z)",
    "Cubic": "cos(X) + cos(Y) + cos(Z)",
    "Diamond Lattice": "sin(X)*sin(Y)*sin(Z) + sin(X)*cos(Y)*cos(Z) + cos(X)*sin(Y)*cos(Z) + cos(X)*cos(Y)*sin(Z)",
    "Kelvin": "cos(X) + cos(Y) + cos(Z) + cos(X)*cos(Y) + cos(Y)*cos(Z) + cos(Z)*cos(X)",
    "Primitive": "cos(X) + cos(Y) + cos(Z)",
    "BCC (Sheet)": "cos(X) + cos(Y) + cos(Z) + 2*cos(X)*cos(Y)*cos(Z)",
    "FCC (Sheet)": "cos(X)*cos(Y) + cos(Y)*cos(Z) + cos(Z)*cos(X)",
    "Octet Truss (Sheet)": "4*(cos(X)*cos(Y) + cos(Y)*cos(Z) + cos(Z)*cos(X)) - 3*cos(X)*cos(Y)*cos(Z)",
    "Cubic (Sheet)": "cos(X) + cos(Y) + cos(Z)",
    "BCC (Strut)": "min_d dist(P, BCC strut) < r  |  4 aile, yonler: <111>",
    "FCC (Strut)": "min_d dist(P, FCC strut) < r  |  6 aile, yonler: <110>",
    "Octet Truss (Strut)": "min(dist_BCC, dist_FCC) < r  |  <111> + <110> cubuklar",
    "Cubic (Strut)": "min_d dist(P, Cubic strut) < r  |  3 aile, yonler: <100>",
}

POROUS_EQUATIONS: dict[str, str] = {
    "Voronoi Cell": "phi(X,Y,Z) = d2(X,Y,Z) - d1(X,Y,Z)",
    "Stochastic Foam": "phi(X,Y,Z) = GaussianFilter(white_noise, sigma)",
}

BASE_ALLOWED_CUSTOM_NAMES: set[str] = {
    "X", "Y", "Z", "pi", "e",
    "sin", "cos", "tan",
    "arcsin", "arccos", "arctan",
    "sinh", "cosh", "tanh",
    "sqrt", "abs", "exp", "log", "log10",
    "minimum", "maximum", "where",
}

ALLOWED_CUSTOM_GLOBALS: dict[str, object] = {
    "pi": np.pi,
    "e": np.e,
    "sin": np.sin,
    "cos": np.cos,
    "tan": np.tan,
    "arcsin": np.arcsin,
    "arccos": np.arccos,
    "arctan": np.arctan,
    "sinh": np.sinh,
    "cosh": np.cosh,
    "tanh": np.tanh,
    "sqrt": np.sqrt,
    "abs": np.abs,
    "exp": np.exp,
    "log": np.log,
    "log10": np.log10,
    "minimum": np.minimum,
    "maximum": np.maximum,
    "where": np.where,
}


class _CustomEquationValidator(ast.NodeVisitor):
    """AST visitor that rejects any node type not on the safe-list."""

    SAFE_NODES = (
        ast.Expression, ast.BinOp, ast.UnaryOp, ast.Call,
        ast.Name, ast.Load, ast.Constant,
        ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod,
        ast.USub, ast.UAdd,
        ast.Tuple, ast.List,
        ast.Compare, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
    )

    def __init__(self, allowed_names: set[str], allowed_call_names: set[str] | None = None) -> None:
        super().__init__()
        self.allowed_names = allowed_names
        self.allowed_call_names = allowed_call_names or set(ALLOWED_CUSTOM_GLOBALS)

    def generic_visit(self, node: ast.AST) -> None:
        if not isinstance(node, self.SAFE_NODES):
            raise ValueError(f"Unsupported expression element: {type(node).__name__}")
        super().generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:
        if node.id not in self.allowed_names:
            raise ValueError(f"Unsupported symbol: {node.id}")

    def visit_Call(self, node: ast.Call) -> None:
        if not isinstance(node.func, ast.Name) or node.func.id not in self.allowed_call_names:
            raise ValueError("Only predefined math functions can be used.")
        self.generic_visit(node)


def tpms_library(
    name: str,
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
) -> np.ndarray:
    """Evaluate a TPMS nodal/level-set approximation on phase-space grids.

    Uses NumPy lambdas directly.  Numba @vectorize was benchmarked and found
    to be consistently slower than NumPy's SVML-backed trig ufuncs across all
    practical grid sizes, so the JIT path is bypassed.

    Most named families trace to Schwarz/Schoen TPMS literature; individual
    expressions that are engineering approximations should be checked against a
    primary source before publication-grade claims are made.
    """
    lookup_name = _canonical_surface_name(name).replace("_", " ")
    func = TPMS_FUNCTIONS.get(lookup_name, TPMS_FUNCTIONS["Gyroid"])
    return func(x_grid, y_grid, z_grid)


def auxetic_library(
    name: str,
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
) -> np.ndarray:
    """Evaluate a procedural auxetic implicit motif.

    Reference status: [SOURCE NEEDED] for the exact coefficients in these
    implicit approximations.
    """
    func = AUXETIC_FUNCTIONS.get(name, AUXETIC_FUNCTIONS["ReEntrant"])
    return func(x_grid, y_grid, z_grid)


def lattice_library(
    name: str,
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
) -> np.ndarray:
    """Evaluate a lattice implicit function or distance field.

    Strut variants (BCC/FCC/Cubic Strut) use periodic distance fields.
    """
    canonical = _canonical_surface_name(name)
    func = LATTICE_FUNCTIONS.get(canonical, LATTICE_FUNCTIONS["BCC (Sheet)"])
    return func(x_grid, y_grid, z_grid)


def get_lattice_equation(name: str, family: str = "tpms") -> str:
    """Return the display equation for a structure family.

    Source status:
    - TPMS names are tied to Schwarz/Schoen/Karcher-Polthier style TPMS
      literature, but some equations are nodal approximations.
    - Auxetic and several lattice convenience equations need exact source
      verification before being described as literature-derived formulas.
    """
    canonical_name = _canonical_surface_name(name)
    if family == "auxetic":
        return AUXETIC_EQUATIONS.get(canonical_name, AUXETIC_EQUATIONS["ReEntrant"])
    if family == "lattice":
        return LATTICE_EQUATIONS.get(canonical_name, LATTICE_EQUATIONS["BCC (Sheet)"])
    if family == "porous":
        return POROUS_EQUATIONS.get(canonical_name, POROUS_EQUATIONS["Voronoi Cell"])
    lookup_name = canonical_name.replace("_", " ")
    return TPMS_EQUATIONS.get(lookup_name, TPMS_EQUATIONS["Gyroid"])


def _canonical_surface_name(name: str) -> str:
    text = (name or "").strip()
    if text.endswith(EXPERIMENTAL_REFERENCE_SUFFIX):
        text = text[: -len(EXPERIMENTAL_REFERENCE_SUFFIX)]
    return text


_COORD_VARS = {"x": "X", "y": "Y", "z": "Z"}
_FUNC_NAMES = sorted(ALLOWED_CUSTOM_GLOBALS, key=len, reverse=True)  # longest first to avoid partial matches


def _normalize_expression(expr: str) -> str:
    """Normalize case: x/y/z → X/Y/Z and function names → lowercase."""
    for lower, upper in _COORD_VARS.items():
        expr = re.sub(rf"\b{lower}\b", upper, expr, flags=re.IGNORECASE)
    for name in _FUNC_NAMES:
        expr = re.sub(rf"\b{re.escape(name)}\b", name, expr, flags=re.IGNORECASE)
    expr = re.sub(r"\bpi\b", "pi", expr, flags=re.IGNORECASE)
    return expr


def extract_equation_parameters(expression: str) -> list[str]:
    """Return user-defined parameter names found in expression (non-reserved identifiers)."""
    if not expression:
        return []
    try:
        normalized = _normalize_expression(expression.strip())
        tree = ast.parse(normalized, mode="eval")
    except SyntaxError:
        return []
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    return sorted(names - BASE_ALLOWED_CUSTOM_NAMES)


def evaluate_custom_equation(
    expression: str,
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
    parameters: dict[str, float] | None = None,
    extra_globals: dict[str, object] | None = None,
) -> np.ndarray:
    """Parse, validate, and evaluate a user-supplied implicit-surface equation.

    Variables X, Y, Z map to the phase-space grids.  Only numpy math functions
    from ALLOWED_CUSTOM_GLOBALS are permitted; arbitrary Python is rejected by
    the AST validator before eval() is ever called.
    """
    expression = _normalize_expression((expression or "").strip())
    if not expression:
        raise ValueError("Custom equation is empty.")

    try:
        parsed = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"Invalid custom equation syntax: {exc.msg}") from exc

    parameter_values = dict(parameters or {})
    runtime_globals = dict(ALLOWED_CUSTOM_GLOBALS)
    if extra_globals:
        runtime_globals.update(extra_globals)
    allowed_names = BASE_ALLOWED_CUSTOM_NAMES | set(parameter_values) | set(runtime_globals)
    _CustomEquationValidator(allowed_names, set(runtime_globals)).visit(parsed)
    compiled = compile(parsed, "<custom-equation>", "eval")

    local_scope: dict[str, object] = {
        **runtime_globals,
        "X": x_grid,
        "Y": y_grid,
        "Z": z_grid,
        **parameter_values,
    }
    result = eval(compiled, {"__builtins__": {}}, local_scope)  # noqa: S307
    return np.asarray(result, dtype=float)


def parse_custom_parameters(raw_text: str) -> dict[str, float]:
    parameters: dict[str, float] = {}
    text = (raw_text or "").strip()
    if not text:
        return parameters

    for line_no, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            raise ValueError(f"Parameter line {line_no} must contain '='.")
        name, value_text = [part.strip() for part in stripped.split("=", 1)]
        if not name:
            raise ValueError(f"Parameter line {line_no} is missing a name.")
        if not name.replace("_", "").isalnum() or not (name[0].isalpha() or name[0] == "_"):
            raise ValueError(f"Parameter '{name}' is not a valid symbol.")
        if name in BASE_ALLOWED_CUSTOM_NAMES:
            raise ValueError(f"Parameter '{name}' conflicts with a reserved symbol.")
        try:
            parameters[name] = float(value_text)
        except ValueError as exc:
            raise ValueError(f"Parameter '{name}' must be numeric.") from exc
    return parameters
