from collections.abc import Mapping, Sequence

from services.application_edition_constants import (
    PUBLIC_RELEASE_DEFAULT_MAIN_TAB_ID,
    PUBLIC_RELEASE_ENABLED_MAIN_TAB_IDS,
)


def is_main_tab_available(main_tab_id: str) -> bool:
    """Return whether the public release exposes a main application tab."""
    return main_tab_id in PUBLIC_RELEASE_ENABLED_MAIN_TAB_IDS


def available_main_tabs(main_tabs: Sequence[tuple[str, str]]) -> list[tuple[str, str]]:
    """Return only main tabs enabled for the public release."""
    return [tab for tab in main_tabs if is_main_tab_available(tab[0])]


def available_sub_tabs(sub_tabs: Mapping[str, Sequence[str]]) -> dict[str, list[str]]:
    """Return sub-tab catalogs belonging to enabled public-release tabs."""
    return {
        tab_id: list(modes)
        for tab_id, modes in sub_tabs.items()
        if is_main_tab_available(tab_id)
    }


def resolve_main_tab(main_tab_id: str, sub_tabs: Mapping[str, Sequence[str]]) -> str:
    """Resolve saved navigation to an enabled tab without reviving gated paths."""
    if main_tab_id in sub_tabs:
        return main_tab_id
    if PUBLIC_RELEASE_DEFAULT_MAIN_TAB_ID in sub_tabs:
        return PUBLIC_RELEASE_DEFAULT_MAIN_TAB_ID
    return next(iter(sub_tabs))

