from __future__ import annotations

from mode_catalog import MAIN_TABS, MODE_TITLES, SUB_TABS


def navigation_capabilities() -> dict[str, object]:
    """Return the complete desktop navigation catalog for browser rendering."""
    return {
        "tabs": [
            {
                "id": tab_id,
                "label": label,
                "subTabs": [_sub_tab(mode) for mode in SUB_TABS.get(tab_id, ())],
            }
            for tab_id, label in MAIN_TABS
        ]
    }


def _sub_tab(mode: str) -> dict[str, str]:
    return {"id": mode, "label": MODE_TITLES.get(mode, mode)}

