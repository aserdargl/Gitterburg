from __future__ import annotations

"""
JIT-accelerated element-wise kernels for TPMS / lattice / auxetic implicit
surface evaluation.

Uses Numba's @vectorize to compile element-wise trig expressions to native SIMD
machine code.  Key benefits over plain NumPy lambdas:

  * Zero intermediate array allocations — each element is computed in a single
    pass without creating temporary sin/cos arrays.
  * Automatic SIMD vectorisation via the 'fastmath' flag.
  * cache=True writes the compiled binary to __pycache__ so the one-time JIT
    warm-up (≈1-3 s per kernel on first run) is amortised across sessions.

If Numba is not installed the module sets NUMBA_AVAILABLE = False and exposes
empty dicts.  core/libraries.py falls back to the existing NumPy lambdas.
"""

try:
    import importlib
    import math

    _numba = importlib.import_module("numba")
    _vec = getattr(_numba, "vectorize")
    _SIG = ["float32(float32, float32, float32)", "float64(float64, float64, float64)"]
    _kw: dict = {"cache": True, "fastmath": True}

    # ── TPMS kernels ──────────────────────────────────────────────────────────

    @_vec(_SIG, **_kw)
    def _gyroid(x, y, z):  # type: ignore[misc]
        return math.sin(x) * math.cos(y) + math.sin(y) * math.cos(z) + math.sin(z) * math.cos(x)

    @_vec(_SIG, **_kw)
    def _schwarz_p(x, y, z):  # type: ignore[misc]
        return math.cos(x) + math.cos(y) + math.cos(z)

    @_vec(_SIG, **_kw)
    def _schwarz_d(x, y, z):  # type: ignore[misc]
        return math.cos(x) * math.cos(y) * math.cos(z) - math.sin(x) * math.sin(y) * math.sin(z)

    @_vec(_SIG, **_kw)
    def _diamond(x, y, z):  # type: ignore[misc]
        return (
            math.sin(x) * math.sin(y) * math.sin(z)
            + math.sin(x) * math.cos(y) * math.cos(z)
            + math.cos(x) * math.sin(y) * math.cos(z)
            + math.cos(x) * math.cos(y) * math.sin(z)
        )

    @_vec(_SIG, **_kw)
    def _neovius(x, y, z):  # type: ignore[misc]
        return 3.0 * (math.cos(x) + math.cos(y) + math.cos(z)) + 4.0 * math.cos(x) * math.cos(y) * math.cos(z)

    @_vec(_SIG, **_kw)
    def _lidinoid(x, y, z):  # type: ignore[misc]
        return (
            math.sin(x) * math.sin(2.0 * y) * math.cos(z)
            + math.sin(2.0 * x) * math.cos(y) * math.sin(z)
            + math.cos(x) * math.sin(y) * math.sin(2.0 * z)
            - math.cos(2.0 * x) * math.cos(2.0 * y)
            - math.cos(2.0 * x) * math.cos(2.0 * z)
            - math.cos(2.0 * y) * math.cos(2.0 * z)
            + 0.3
        )

    @_vec(_SIG, **_kw)
    def _iwp(x, y, z):  # type: ignore[misc]
        return (
            2.0 * (math.cos(x) * math.cos(y) + math.cos(y) * math.cos(z) + math.cos(z) * math.cos(x))
            - (math.cos(2.0 * x) + math.cos(2.0 * y) + math.cos(2.0 * z))
        )

    @_vec(_SIG, **_kw)
    def _frd(x, y, z):  # type: ignore[misc]
        return (
            4.0 * math.cos(x) * math.cos(y) * math.cos(z)
            - (
                math.cos(2.0 * x) * math.cos(2.0 * y)
                + math.cos(2.0 * y) * math.cos(2.0 * z)
                + math.cos(2.0 * z) * math.cos(2.0 * x)
            )
        )

    @_vec(_SIG, **_kw)
    def _pmy(x, y, z):  # type: ignore[misc]
        return (
            2.0 * math.cos(x) * math.cos(y) * math.cos(z)
            + math.sin(2.0 * x) * math.sin(y)
            + math.sin(2.0 * y) * math.sin(z)
            + math.sin(2.0 * z) * math.sin(x)
        )

    @_vec(_SIG, **_kw)
    def _fischer_koch_s(x, y, z):  # type: ignore[misc]
        return (
            math.cos(2.0 * x) * math.sin(y) * math.cos(z)
            + math.cos(x) * math.cos(2.0 * y) * math.sin(z)
            + math.sin(x) * math.cos(y) * math.cos(2.0 * z)
        )

    @_vec(_SIG, **_kw)
    def _fischer_koch_y(x, y, z):  # type: ignore[misc]
        return (
            math.cos(x) * math.cos(y) * math.cos(z)
            + math.sin(x) * math.sin(y) * math.sin(z)
            + math.sin(2.0 * x) * math.sin(y)
            + math.cos(x) * math.sin(2.0 * y)
            + math.sin(x) * math.sin(2.0 * z)
            + math.sin(2.0 * x) * math.cos(z)
            + math.sin(2.0 * y) * math.sin(z)
            + math.cos(y) * math.sin(2.0 * z)
        )

    @_vec(_SIG, **_kw)
    def _split_p(x, y, z):  # type: ignore[misc]
        return (
            1.1 * (
                math.sin(2.0 * x) * math.cos(y) * math.sin(z)
                + math.sin(2.0 * y) * math.cos(z) * math.sin(x)
                + math.sin(2.0 * z) * math.cos(x) * math.sin(y)
            )
            - 0.2 * (
                math.cos(2.0 * x) * math.cos(2.0 * y)
                + math.cos(2.0 * y) * math.cos(2.0 * z)
                + math.cos(2.0 * z) * math.cos(2.0 * x)
            )
            - 0.4 * (math.cos(2.0 * x) + math.cos(2.0 * y) + math.cos(2.0 * z))
        )

    @_vec(_SIG, **_kw)
    def _tubular_p(x, y, z):  # type: ignore[misc]
        return (
            math.cos(x) + math.cos(y) + math.cos(z)
            - 0.5 * (
                math.cos(x) * math.cos(y)
                + math.cos(y) * math.cos(z)
                + math.cos(z) * math.cos(x)
            )
        )

    @_vec(_SIG, **_kw)
    def _tubular_g(x, y, z):  # type: ignore[misc]
        return (
            math.sin(x) * math.cos(y) + math.sin(y) * math.cos(z) + math.sin(z) * math.cos(x)
            - 0.2 * (math.cos(2.0 * x) + math.cos(2.0 * y) + math.cos(2.0 * z))
        )

    @_vec(_SIG, **_kw)
    def _schwarz_clp(x, y, z):  # type: ignore[misc]
        return (
            math.sin(x) * math.cos(y) + math.sin(y) * math.cos(z) + math.sin(z) * math.cos(x)
            + 0.3 * (
                math.cos(2.0 * x) * math.cos(2.0 * y)
                + math.cos(2.0 * y) * math.cos(2.0 * z)
                + math.cos(2.0 * z) * math.cos(2.0 * x)
            )
        )

    @_vec(_SIG, **_kw)
    def _bcc_implicit(x, y, z):  # type: ignore[misc]
        return math.cos(x) + math.cos(y) + math.cos(z) + 2.0 * math.cos(x) * math.cos(y) * math.cos(z)

    @_vec(_SIG, **_kw)
    def _lonsdaleite(x, y, z):  # type: ignore[misc]
        return (
            math.cos(x) * math.cos(y) + math.cos(y) * math.cos(z) + math.cos(z) * math.cos(x)
            + 0.5 * (math.cos(x) + math.cos(y) + math.cos(z))
        )

    @_vec(_SIG, **_kw)
    def _octo(x, y, z):  # type: ignore[misc]
        return (
            4.0 * (math.cos(x) * math.cos(y) + math.cos(y) * math.cos(z) + math.cos(z) * math.cos(x))
            - 3.0 * math.cos(x) * math.cos(y) * math.cos(z)
        )

    @_vec(_SIG, **_kw)
    def _schwarz_h(x, y, z):  # type: ignore[misc]
        return (
            math.cos(x) + math.cos(y) + math.cos(z)
            + math.cos(x) * math.cos(y)
            + math.cos(y) * math.cos(z)
            + math.cos(z) * math.cos(x)
        )

    @_vec(_SIG, **_kw)
    def _kp_minimal(x, y, z):  # type: ignore[misc]
        return (
            0.5 * (math.cos(x) + math.cos(y) + math.cos(z))
            + math.cos(x) * math.cos(y) * math.cos(z)
        )

    # ── Lattice kernels ───────────────────────────────────────────────────────

    @_vec(_SIG, **_kw)
    def _fcc_lattice(x, y, z):  # type: ignore[misc]
        return math.cos(x) * math.cos(y) + math.cos(y) * math.cos(z) + math.cos(z) * math.cos(x)

    @_vec(_SIG, **_kw)
    def _octet_truss(x, y, z):  # type: ignore[misc]
        return (
            4.0 * (math.cos(x) * math.cos(y) + math.cos(y) * math.cos(z) + math.cos(z) * math.cos(x))
            - 3.0 * math.cos(x) * math.cos(y) * math.cos(z)
        )

    @_vec(_SIG, **_kw)
    def _cubic(x, y, z):  # type: ignore[misc]
        return math.cos(x) + math.cos(y) + math.cos(z)

    @_vec(_SIG, **_kw)
    def _diamond_lattice(x, y, z):  # type: ignore[misc]
        return (
            math.sin(x) * math.sin(y) * math.sin(z)
            + math.sin(x) * math.cos(y) * math.cos(z)
            + math.cos(x) * math.sin(y) * math.cos(z)
            + math.cos(x) * math.cos(y) * math.sin(z)
        )

    @_vec(_SIG, **_kw)
    def _kelvin(x, y, z):  # type: ignore[misc]
        return (
            math.cos(x) + math.cos(y) + math.cos(z)
            + math.cos(x) * math.cos(y)
            + math.cos(y) * math.cos(z)
            + math.cos(z) * math.cos(x)
        )

    # ── Auxetic kernels ───────────────────────────────────────────────────────

    @_vec(_SIG, **_kw)
    def _reentrant(x, y, z):  # type: ignore[misc]
        return math.cos(x) + math.cos(y) + 0.55 * math.cos(z) - 0.65 * math.sin(x) * math.sin(y)

    @_vec(_SIG, **_kw)
    def _bowtie(x, y, z):  # type: ignore[misc]
        return math.cos(x) * math.cos(y) - 0.45 * (math.sin(2.0 * x) + math.sin(2.0 * y)) + 0.35 * math.cos(z)

    @_vec(_SIG, **_kw)
    def _chiral(x, y, z):  # type: ignore[misc]
        return (
            math.sin(x) * math.cos(y) - math.sin(y) * math.cos(x)
            + 0.45 * math.cos(z)
            + 0.25 * math.sin(x + y + z)
        )

    @_vec(_SIG, **_kw)
    def _arrowhead(x, y, z):  # type: ignore[misc]
        return 0.9 * math.cos(x) + 0.9 * math.cos(y) - 0.65 * math.sin(x + y) + 0.25 * math.cos(2.0 * z)

    @_vec(_SIG, **_kw)
    def _double_arrow(x, y, z):  # type: ignore[misc]
        return (
            0.7 * (math.cos(x) + math.cos(y))
            - 0.55 * (math.sin(2.0 * x) * math.sin(y) + math.sin(2.0 * y) * math.sin(x))
            + 0.3 * math.cos(z)
        )

    @_vec(_SIG, **_kw)
    def _star_reentrant(x, y, z):  # type: ignore[misc]
        return (
            math.cos(x) + math.cos(y)
            - 0.4 * math.cos(x + y)
            - 0.35 * math.cos(x - y)
            + 0.25 * math.cos(2.0 * z)
        )

    @_vec(_SIG, **_kw)
    def _rotating_square(x, y, z):  # type: ignore[misc]
        return math.cos(x) * math.cos(y) - 0.55 * math.sin(x) * math.sin(y) + 0.25 * math.cos(2.0 * z)

    @_vec(_SIG, **_kw)
    def _rotating_triangle(x, y, z):  # type: ignore[misc]
        return (
            math.cos(x) + math.cos(y) + math.cos(x + y)
            - 0.75 * math.sin(x - y)
            + 0.2 * math.cos(z)
        )

    @_vec(_SIG, **_kw)
    def _hexachiral(x, y, z):  # type: ignore[misc]
        return (
            math.sin(x) * math.cos(y) + math.sin(y) * math.cos(x + y)
            + 0.45 * math.cos(z)
            + 0.18 * math.sin(2.0 * x - y)
        )

    @_vec(_SIG, **_kw)
    def _trichiral(x, y, z):  # type: ignore[misc]
        return math.sin(x) + math.sin(y) + math.sin(x + y) + 0.4 * math.cos(z) - 0.35 * math.cos(x - y)

    @_vec(_SIG, **_kw)
    def _anti_trichiral(x, y, z):  # type: ignore[misc]
        return (
            math.sin(x) * math.cos(y) - math.sin(y) * math.cos(x + y)
            + 0.4 * math.cos(z)
            - 0.25 * math.sin(x + 2.0 * y)
        )

    @_vec(_SIG, **_kw)
    def _anti_tetrachiral(x, y, z):  # type: ignore[misc]
        return (
            math.sin(x) * math.cos(y) - math.sin(y) * math.cos(x)
            + 0.35 * (math.cos(2.0 * x) - math.cos(2.0 * y))
            + 0.35 * math.cos(z)
        )

    @_vec(_SIG, **_kw)
    def _missing_rib(x, y, z):  # type: ignore[misc]
        return (
            math.cos(x) * math.cos(y)
            - 0.35 * math.sin(2.0 * x)
            + 0.35 * math.sin(2.0 * y)
            + 0.28 * math.cos(z)
        )

    @_vec(_SIG, **_kw)
    def _sinusoidal_ligaments(x, y, z):  # type: ignore[misc]
        return (
            math.sin(x + 0.65 * math.sin(y))
            + math.sin(y + 0.65 * math.sin(x))
            + 0.35 * math.cos(z)
        )

    # ── Public lookup dicts ───────────────────────────────────────────────────

    JIT_TPMS_FUNCTIONS: dict = {
        "Gyroid": _gyroid,
        "Schwarz P": _schwarz_p,
        "Schwarz D": _schwarz_d,
        "Diamond": _diamond,
        "Neovius": _neovius,
        "Lidinoid": _lidinoid,
        "IWP": _iwp,
        "Schoen IWP": _iwp,
        "FRD": _frd,
        "PMY": _pmy,
        "Fischer Koch S": _fischer_koch_s,
        "Fischer Koch Y": _fischer_koch_y,
        "Split P": _split_p,
        "Tubular P": _tubular_p,
        "Tubular G": _tubular_g,
        "Schwarz CLP": _schwarz_clp,
        "BCC": _bcc_implicit,
        "Lonsdaleite": _lonsdaleite,
        "Octo": _octo,
        "Schwarz H": _schwarz_h,
        "KP Minimal": _kp_minimal,
    }

    JIT_LATTICE_FUNCTIONS: dict = {
        "BCC": _bcc_implicit,
        "BCC (Sheet)": _bcc_implicit,
        "FCC": _fcc_lattice,
        "FCC (Sheet)": _fcc_lattice,
        "Octet Truss": _octet_truss,
        "Octet Truss (Sheet)": _octet_truss,
        "Cubic": _cubic,
        "Cubic (Sheet)": _cubic,
        "Primitive": _cubic,
        "Diamond Lattice": _diamond_lattice,
        "Kelvin": _kelvin,
    }

    JIT_AUXETIC_FUNCTIONS: dict = {
        "ReEntrant": _reentrant,
        "Bowtie": _bowtie,
        "Chiral": _chiral,
        "Arrowhead": _arrowhead,
        "Double Arrow": _double_arrow,
        "Star ReEntrant": _star_reentrant,
        "Rotating Square": _rotating_square,
        "Rotating Triangle": _rotating_triangle,
        "HexaChiral": _hexachiral,
        "TriChiral": _trichiral,
        "Anti TriChiral": _anti_trichiral,
        "Anti TetraChiral": _anti_tetrachiral,
        "Missing Rib": _missing_rib,
        "Sinusoidal Ligaments": _sinusoidal_ligaments,
    }

    NUMBA_AVAILABLE: bool = True

except Exception:  # numba not installed or compilation error → silent fallback
    JIT_TPMS_FUNCTIONS: dict = {}  # type: ignore[assignment]
    JIT_LATTICE_FUNCTIONS: dict = {}  # type: ignore[assignment]
    JIT_AUXETIC_FUNCTIONS: dict = {}  # type: ignore[assignment]
    NUMBA_AVAILABLE: bool = False  # type: ignore[assignment]
