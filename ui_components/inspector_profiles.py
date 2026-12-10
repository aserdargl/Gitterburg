"""Semantic groups for each workspace's single-column inspector."""

from mode_catalog import SUB_TABS
from modules.printing.catalog import TAB_BY_MODE as PRINTING_TAB_BY_MODE

WORKSPACE_BY_MODE = {mode: workspace for workspace, modes in SUB_TABS.items() for mode in modes}

DEFAULT_PROFILE = (
    ("structure", ("parameters", "unit_cell", "regions", "pattern")),
    ("boundary", ("sample",)),
    ("advanced", ()),
)

WORKSPACE_PROFILES = {
    "porous": (
        ("parameters", ("parameters",)),
        ("boundary", ("sample",)),
        ("analysis", ()),
    ),
    "multiple": (
        ("workspace", ("workspace",)),
        ("structure", ("parameters", "porous", "variant_buttons", "variants")),
        ("advanced", ()),
    ),
    "fusion": (
        ("composition", ("regions", "parameters", "unit_cell")),
        ("placement", ("sample",)),
        ("advanced", ()),
    ),
    "advanced": (
        ("equation", ("equation", "parameters")),
        ("boundary", ("sample",)),
        ("analysis", ()),
    ),
    "texture": (
        ("select_surface", ("selection",)),
        (None, ("resolution",)),
        (None, ("operation",)),
        (None, ("displacement",)),
        (None, ("mapping",)),
        (None, ("equation",)),
        (None, ("coating",)),
        (None, ("pattern",)),
        (None, ("alignment",)),
        (None, ("operation_tree",)),
    ),
    **dict.fromkeys(PRINTING_TAB_BY_MODE.values(), (
        (None, ("printer",)),
        (None, ("plate",)),
        (None, ("parameters",)),
        (None, ("supports",)),
    )),
}

MODE_PROFILES = {
    "Gyroid-Diamond Morphing": (
        ("dimensions", ("sample",)),
        ("structure", ("morph",)),
    ),
    "Region Studio": (("source", ("source",)), ("regions", ("regions",))),
    "Contacts": (("contacts", ("contacts",)),),
    "Custom Field": (
        ("equation", ("equation", "parameters", "unit_cell")),
        ("boundary", ("sample",)),
        ("advanced", ()),
    ),
}


def inspector_profile(mode: str) -> tuple:
    """Return the ordered captions and section keys for a page."""
    return MODE_PROFILES.get(mode, WORKSPACE_PROFILES.get(WORKSPACE_BY_MODE.get(mode), DEFAULT_PROFILE))
