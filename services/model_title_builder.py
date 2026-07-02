from __future__ import annotations

from typing import Any

from services.advanced_porous_generators import ADVANCED_POROUS_MODES
from services.model_service_constants import FUSION_SEQUENTIAL_MODES


FUSION_TITLE_MODES = FUSION_SEQUENTIAL_MODES | {"Fusion", "Fusion Studio"}


def build_model_title(mode: str, values: dict[str, Any]) -> str:
    """Build the display title for a generated model."""
    if mode in ADVANCED_POROUS_MODES:
        return mode
    if mode in _STATIC_TITLE_BUILDERS:
        return _STATIC_TITLE_BUILDERS[mode](values)
    if mode == "Hybrid":
        return _hybrid_title(values)
    if mode in FUSION_TITLE_MODES:
        return _fusion_title(mode, values)
    return _default_title(mode, values)


def _waffle_title(values: dict[str, Any]) -> str:
    return "Waffle Slab"


def _folded_plate_title(values: dict[str, Any]) -> str:
    return f"Folded Plate | {int(round(values.get('fold_count', 1)))} folds"


def _shell_title(values: dict[str, Any]) -> str:
    return f"Shell | {values.get('shell_type', 'Dome')}"


def _hierarchic_title(values: dict[str, Any]) -> str:
    return f"{values.get('tpms', '')} + {values['tpms_secondary']} ({values.get('secondary_family', 'tpms')}) | Hierarchic"


def _shift_title(values: dict[str, Any]) -> str:
    return f"{values.get('tpms', '')} | Shift {values['shift_angle']:.1f}\u00b0"


def _custom_field_title(values: dict[str, Any]) -> str:
    return values.get("custom_name", "Custom Field")


def _hybrid_title(values: dict[str, Any]) -> str:
    names = _structure_names(values)
    return (" + ".join(names) if names else "Custom") + " | Hybrid"


def _fusion_title(mode: str, values: dict[str, Any]) -> str:
    names = _structure_names(values)
    return " + ".join(names) + f" | {mode}" if names else mode


def _structure_names(values: dict[str, Any]) -> list[str]:
    structures = values.get("structures", [])
    names = [str(structure.get("name", structure.get("tpms", ""))).strip() for structure in structures]
    return [name for name in names if name]


def _default_title(mode: str, values: dict[str, Any]) -> str:
    tpms = values.get("tpms", "")
    if mode in _SUFFIX_TITLES:
        return f"{tpms} | {_SUFFIX_TITLES[mode]}"
    return tpms


_STATIC_TITLE_BUILDERS = {
    "Weierstrass Parametric": lambda values: f"{values.get('weierstrass_surface', 'Weierstrass')} | Parametric",
    "Weierstrass Implicit": lambda values: f"{values.get('weierstrass_surface', 'Weierstrass')} | Implicit",
    "Waffle Slabs": _waffle_title,
    "Folded Plate Structures": _folded_plate_title,
    "Shell Structures": _shell_title,
    "Hierarchic": _hierarchic_title,
    "Voronoi Cell": lambda values: "Voronoi Cell",
    "Advanced Voronoi": lambda values: "Advanced Voronoi",
    "Stochastic Foam": lambda values: "Stochastic Foam",
    "Shift": _shift_title,
    "Custom Field": _custom_field_title,
}

_SUFFIX_TITLES = {
    "Auxetic": "Auxetic",
    "Anisotropic": "Anisotropic",
    "Graded": "Cell Size Grading",
    "Gradient": "Gradient",
}
