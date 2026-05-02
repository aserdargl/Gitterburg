C_BG_MAIN = "#F0E8D4"
C_BG_SOFT = "#F7F3E6"
C_BG_PANEL = "#FDFAF0"
C_BG_HEADER = "#D8BF68"
C_BG_HEADER_DARK = "#1E3018"
C_BORDER = "#C0AE7A"
C_BTN_GREEN = "#47622C"
C_BTN_BEIGE = "#857F64"
C_BTN_RED = "#9E3828"
C_BTN_BLUE = "#2A4D78"
C_TEXT_BLUE = "#224068"
MODEL_COLOR = "#3B5323"
EXPERIMENTAL_REFERENCE_SUFFIX = " [Experimental / Reference Needed]"


def _mark_reference_needed(name: str) -> str:
    return f"{name}{EXPERIMENTAL_REFERENCE_SUFFIX}"

LATTICE_STRUT_ITEMS = [
    "BCC (Strut)",
    "FCC (Strut)",
    "Octet Truss (Strut)",
    "Cubic (Strut)",
]

LATTICE_SHEET_ITEMS = [
    "BCC (Sheet)",
    "FCC (Sheet)",
    "Octet Truss (Sheet)",
    "Cubic (Sheet)",
    _mark_reference_needed("Diamond Lattice"),
    "Kelvin",
    "Primitive",
]

LATTICE_ITEMS = LATTICE_STRUT_ITEMS + LATTICE_SHEET_ITEMS

TPMS_ITEMS = [
    "Gyroid",
    "Schwarz P",
    "Schwarz D",
    _mark_reference_needed("Diamond"),
    "Neovius",
    _mark_reference_needed("Lidinoid"),
    "IWP",
    "FRD",
    "PMY",
    "Fischer Koch S",
    _mark_reference_needed("Fischer Koch Y"),
    "Split P",
    "Tubular P",
    "Tubular G",
    _mark_reference_needed("Schwarz CLP"),
    "Schoen IWP",
    "Lonsdaleite",
    "Octo",
    "Schwarz H",
    "KP Minimal",
]
AXES_ITEMS = ["X", "Y", "Z"]
AUXETIC_ITEMS = [
    "ReEntrant",
    "Bowtie",
    "Chiral",
    "Arrowhead",
    "Double Arrow",
    "Star ReEntrant",
    "Rotating Square",
    "Rotating Triangle",
    "HexaChiral",
    "TriChiral",
    "Anti TriChiral",
    "Anti TetraChiral",
    "Missing Rib",
    "Sinusoidal Ligaments",
]
POROUS_ITEMS = [
    "Voronoi Cell",
    "Advanced Voronoi",
    "Stochastic Foam",
]

TAB_WIDTHS = {
    "Normal": 84,
    "Gradient": 92,
    "Hybrid": 84,
    "Anisotropic": 104,
    "Cell Size Grading": 132,
    "Shift": 76,
    "Auxetic": 84,
    "Hierarchic": 100,
}
