"""Porous contributions to the existing specialized page registry."""

from .catalog import ADVANCED_POROUS_MODES, STANDARD_MODES


def page_routes(family_route):
    """Contribute routes using the host factory without importing its registry."""
    return (
        family_route(frozenset(ADVANCED_POROUS_MODES), "_create_advanced_porous_page"),
        family_route(STANDARD_MODES, "_create_porous_page"),
    )
