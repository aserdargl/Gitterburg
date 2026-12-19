"""Semantic groups for each workspace's single-column inspector."""

from mode_catalog import SUB_TABS
from modules.printing.catalog import TAB_BY_MODE as PRINTING_TAB_BY_MODE

WORKSPACE_BY_MODE = {mode: workspace for workspace, modes in SUB_TABS.items() for mode in modes}

DEFAULT_PROFILE = (
    ("structure", ("parameters", "unit_cell", "pattern")),
    ("boundary", ("sample",)),
    ("advanced", ()),
)

WORKSPACE_PROFILES = {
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
    "Weave": ((None, ("body",)), (None, ("network",)), (None, ("solid",)), (None, ("thickness",)), (None, ("fem",)), (None, ("wrap",)), (None, ("cut",)), (None, ("frame",)), (None, ("straps",)), (None, ("surfaces",)), (None, ("density",)), (None, ("profile",)), (None, ("axis",)), (None, ("modifiers",)), (None, ("ffd",)), (None, ("sketch",)), (None, ("spline",)), (None, ("links",))),
    "Architecture Regions": (
        ("structure", ("parameters", "regions")),
        *DEFAULT_PROFILE[1:],
    ),
    "Region Studio": (("source", ("source",)), ("regions", ("regions",))),
    "Contacts": (("contacts", ("contacts",)),),
}


def inspector_profile(mode: str) -> tuple:
    """Return the ordered captions and section keys for a page."""
    return MODE_PROFILES.get(mode, WORKSPACE_PROFILES.get(WORKSPACE_BY_MODE.get(mode), DEFAULT_PROFILE))
