from __future__ import annotations

import json
from copy import deepcopy
from functools import lru_cache
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from constants import (
    CUSTOM_EQUATION_CATALOG_FILE,
    LATTICE_ITEMS,
    POROUS_ITEMS,
    RESEARCH_LATTICE_ITEMS,
    TPMS_ITEMS,
    TPMS_LEGACY_ALIASES,
    TRUSS_LATTICE_LABEL,
)
from services.app_data_paths import app_data_file

CUSTOM_EQUATION_FAMILIES = ("tpms", "lattice", "porous")
CUSTOM_EQUATION_FAMILY_LABELS = {
    "tpms": "TPMS",
    "lattice": TRUSS_LATTICE_LABEL,
    "porous": "Porous",
}
_CATALOG_VERSION = 1
_ITEMS_KEY = "items"
_VERSION_KEY = "version"
_NAME_KEY = "name"
_FAMILY_KEY = "family"
_EQUATION_KEY = "equation"
_PARAMETERS_KEY = "parameters"


@dataclass(frozen=True)
class CustomEquation:
    """Stored user equation entry."""

    name: str
    family: str
    equation: str
    parameters: str = ""


@dataclass(frozen=True)
class CustomEquationSaveResult:
    """Result of saving a custom equation."""

    ok: bool
    message: str
    item: CustomEquation | None = None


def load_custom_equations(
    family: str | None = None,
    state_file: Path | None = None,
) -> list[CustomEquation]:
    """Return stored custom equations, optionally filtered by family."""
    target_family = normalize_custom_equation_family(family) if family else None
    items = [_item_from_raw(raw) for raw in _load_state(state_file).get(_ITEMS_KEY, [])]
    equations = [item for item in items if item is not None]
    if target_family is None:
        return equations
    return [item for item in equations if item.family == target_family]


def load_custom_equation_names(family: str, state_file: Path | None = None) -> list[str]:
    """Return stored custom equation names for a family."""
    return [item.name for item in load_custom_equations(family, state_file)]


def get_custom_equation(
    family: str,
    name: str,
    state_file: Path | None = None,
) -> CustomEquation | None:
    """Return the matching stored custom equation when it exists."""
    target_family = normalize_custom_equation_family(family)
    target_name = _normalized_name(name)
    for item in load_custom_equations(target_family, state_file):
        if _normalized_name(item.name) == target_name:
            return item
    return None


def save_custom_equation(
    name: str,
    family: str,
    equation: str,
    parameters: str = "",
    state_file: Path | None = None,
) -> CustomEquationSaveResult:
    """Persist a named custom equation, replacing an existing same-family name."""
    item = _validated_item(name, family, equation, parameters)
    if item is None:
        return CustomEquationSaveResult(False, "Name, category, and equation are required.")
    conflict = _reserved_names(item.family)
    if _normalized_name(item.name) in conflict:
        return CustomEquationSaveResult(False, f"{item.name} is a built-in {item.family} name.")
    return _save_valid_item(item, state_file)


def custom_equation_items_for_family(
    family: str,
    built_in_items: list[str] | tuple[str, ...],
    state_file: Path | None = None,
) -> list[str]:
    """Return built-in items followed by stored custom names for the family."""
    items = list(built_in_items)
    existing = {_normalized_name(item) for item in items}
    reserved = _reserved_names(family)
    for name in load_custom_equation_names(family, state_file):
        normalized = _normalized_name(name)
        if normalized not in existing and normalized not in reserved:
            items.append(name)
    return items


def normalize_custom_equation_family(family: str | None) -> str:
    """Return a supported custom equation family key."""
    normalized = (family or "").strip().lower()
    return normalized if normalized in CUSTOM_EQUATION_FAMILIES else ""


def _save_valid_item(
    item: CustomEquation,
    state_file: Path | None = None,
) -> CustomEquationSaveResult:
    path = state_file or _state_file_path()
    items = _without_existing_item(load_custom_equations(state_file=path), item)
    items.append(item)
    _write_state(items, path)
    return CustomEquationSaveResult(True, f"Saved {item.name} to {CUSTOM_EQUATION_FAMILY_LABELS[item.family]}.", item)


def _validated_item(
    name: str,
    family: str,
    equation: str,
    parameters: str,
) -> CustomEquation | None:
    clean_name = " ".join((name or "").split())
    clean_family = normalize_custom_equation_family(family)
    clean_equation = (equation or "").strip()
    if not clean_name or not clean_family or not clean_equation:
        return None
    return CustomEquation(clean_name, clean_family, clean_equation, parameters.strip())


def _without_existing_item(
    items: list[CustomEquation],
    item: CustomEquation,
) -> list[CustomEquation]:
    return [
        current for current in items
        if current.family != item.family or _normalized_name(current.name) != _normalized_name(item.name)
    ]


def _item_from_raw(raw: object) -> CustomEquation | None:
    if not isinstance(raw, dict):
        return None
    item = _validated_item(
        str(raw.get(_NAME_KEY, "")),
        str(raw.get(_FAMILY_KEY, "")),
        str(raw.get(_EQUATION_KEY, "")),
        str(raw.get(_PARAMETERS_KEY, "")),
    )
    return item


def _reserved_names(family: str) -> set[str]:
    lookup = {
        "tpms": [*TPMS_ITEMS, *TPMS_LEGACY_ALIASES],
        "lattice": [*LATTICE_ITEMS, *RESEARCH_LATTICE_ITEMS],
        "porous": POROUS_ITEMS,
    }
    return {_normalized_name(name) for name in lookup.get(family, [])}


def _normalized_name(name: str) -> str:
    return " ".join((name or "").split()).casefold()


def _load_state(state_file: Path | None = None) -> dict[str, Any]:
    path = state_file or _state_file_path()
    try:
        stat = path.stat()
        raw = _read_catalog(str(path.resolve()), stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size)
    except (OSError, json.JSONDecodeError):
        return {_VERSION_KEY: _CATALOG_VERSION, _ITEMS_KEY: []}
    return deepcopy(raw) if isinstance(raw, dict) else {_VERSION_KEY: _CATALOG_VERSION, _ITEMS_KEY: []}


@lru_cache(maxsize=8)
def _read_catalog(path: str, modified_ns: int, created_ns: int, size: int):
    """Reuse unchanged disk contents, including across worker preparation calls."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write_state(items: list[CustomEquation], state_file: Path) -> None:
    state = {
        _VERSION_KEY: _CATALOG_VERSION,
        _ITEMS_KEY: [_item_to_raw(item) for item in items],
    }
    state_file.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    _read_catalog.cache_clear()


def _item_to_raw(item: CustomEquation) -> dict[str, str]:
    return {
        _NAME_KEY: item.name,
        _FAMILY_KEY: item.family,
        _EQUATION_KEY: item.equation,
        _PARAMETERS_KEY: item.parameters,
    }


def _state_file_path() -> Path:
    return app_data_file(CUSTOM_EQUATION_CATALOG_FILE)
