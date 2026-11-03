"""Shared section identities and labels for the compact inspector."""

CELL_INPUT_KEYS = {
    "Normal": ("Normal_cell", "Normal_dens"),
    "Shift": ("Shift_cell", "Shift_dens"),
    "Gradient": ("g_cell",),
}
MODES_WITHOUT_ADVANCED_SECTION = frozenset({"Normal"})
INSPECTOR_SECTION_LABELS = {
    "EN": {"cell_group": "Cell", "advanced_group": "Advanced"},
    "TR": {"cell_group": "H\u00fccre", "advanced_group": "Geli\u015fmi\u015f"},
}
