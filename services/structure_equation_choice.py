from __future__ import annotations

EQUATION_STRUCTURE_ITEM = "Equation"


def items_with_equation_choice(items: list[str]) -> list[str]:
    """Return structure items with the equation entry exactly once at the end."""
    regular_items = [item for item in items if not is_equation_structure(item)]
    return [*regular_items, EQUATION_STRUCTURE_ITEM]


def is_equation_structure(name: object) -> bool:
    """Return whether a structure selector currently requests a custom equation."""
    return str(name or "").strip().casefold() == EQUATION_STRUCTURE_ITEM.casefold()

