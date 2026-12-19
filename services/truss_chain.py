"""Composition rules for periodic truss and TPMS fields, separate from the desktop editors."""

from math import isfinite, radians, tan

from modules.porous.catalog import STANDARD_MODES as POROUS_FIELDS

from services.advanced_assembly_constants import ADVANCED_GRADIENT_CONFIG_KEY

SIMPLE = {"Custom Field", "Normal", "Shift", "Anisotropic", "Graded", "Gradient", "Hierarchic", "Wall Layers"}
GRID = {"Anisotropic", "Graded"}
MODIFIERS = GRID | {"Shift", "Gradient", "Hierarchic", "Wall Layers"}


def shear_coordinates(x, y, z, values):
    shear = tan(radians(values["shift_angle"]))
    axis = values.get("shift_axis", "Z")
    if axis == "X":
        return x, y + shear * x, z + shear * x
    if axis == "Y":
        return x + shear * y, y, z + shear * y
    return x + shear * z, y + shear * z, z


def accepts(mode, key):
    if mode in POROUS_FIELDS:
        return key == "Gradient" or (key == "Shift" and mode != "Stochastic Foam")
    if mode == "Custom Field":
        return key in GRID | {"Gradient", "Shift"}
    if mode == "Hybrid":
        return key in ("Gradient", "Shift")
    return mode in SIMPLE and key in MODIFIERS and mode != key and not conflict({mode, key})


def conflict(keys):
    if len(keys & GRID) > 1:
        return "Anisotropic and Cell Size both set the axis pitches."
    if keys & GRID and "Hierarchic" in keys:
        return "Hierarchic needs one uniform primary cell size."
    if {"Gradient", "Wall Layers"} <= keys:
        return "Wall Layers needs a uniform thickness to check the gap."
    return ""


def compose(mode, values, modifiers):
    """Combine different stages once, regardless of the selected property page."""
    if not modifiers:
        return
    keys = set(modifiers) | {mode}
    reason = conflict(keys)
    if reason:
        raise ValueError(reason)
    for key, params in modifiers.items():
        if not accepts(mode, key):
            raise ValueError(f"{key} cannot be applied to {mode}.")
        values.update(params)
    if values.get("gradient_mode") == "cell_pitch" and (keys & GRID or "Hierarchic" in keys or mode == "Hybrid"):
        raise ValueError("Use a density gradient here. Cell pitch is already defined by the structure.")
    if "Shift" in keys and (not isfinite(values["shift_angle"]) or abs(values["shift_angle"]) >= 89):
        raise ValueError("Shift angle must stay below 89 degrees.")
    if mode in POROUS_FIELDS:
        if "Gradient" in modifiers:
            if values.get("gradient_mode") != "density":
                raise ValueError("Porous fields support density gradients only.")
            for axis in "xyz":
                if values.get("grad_" + axis):
                    for suffix in ("start", "middle", "end"):
                        value = values.get(f"{axis}_{suffix}")
                        if value is not None and not 0 < value < 100:
                            raise ValueError("Porous gradient density must be between 0 and 100%.")
            values["porous_gradient"] = True
        if "Shift" in modifiers:
            values["porous_shift"] = True
        return
    if mode == "Hybrid":
        additions = {}
        if "Gradient" in modifiers:
            additions[ADVANCED_GRADIENT_CONFIG_KEY] = {
                **modifiers["Gradient"], **{k: values[k] for k in ("length", "width", "height")}
            }
            values["assembly_hybrid_enabled"] = values["assembly_gradient_enabled"] = True
        if "Shift" in modifiers:
            if any(s.get("family") not in ("tpms", "lattice") for s in values["structures"]):
                raise ValueError("Hybrid Shift requires periodic structures in all regions.")
            additions["truss_shift"] = modifiers["Shift"]
        values["structures"] = [dict(s, **additions) for s in values["structures"]]
        return
    if "Gradient" in modifiers:
        values["truss_gradient"] = True
        values["thickness_control_mode"] = "density"
    if "Hierarchic" in modifiers:
        values["primary_cell"] = values["cell"]
    if "Wall Layers" in modifiers:
        values["center_gap_enabled"] = True
    if "Anisotropic" in keys:
        pitches = [values["cell_" + axis] for axis in "xyz"]
    elif "Graded" in keys:
        pitches = [values[f"gr_{axis}{end}"] for axis in "xyz" for end in "se"]
    else:
        pitches = []
    if pitches:
        if any(not isfinite(p) or p <= 0 for p in pitches):
            raise ValueError("All axis pitches or cell counts must be positive and finite.")
        # Gradient validation also requires a reference cell. The grid uses the full axis data.
        values.setdefault("cell", min(pitches))
    if "Hierarchic" in keys:
        if not 0 < values["secondary_cell"] < values["primary_cell"]:
            raise ValueError("The secondary cell must be positive and smaller than the primary cell.")
        if not 0 <= values["blend_ratio"] <= 1:
            raise ValueError("Blend strength must be between 0 and 1.")
    if "Wall Layers" in keys and not 0 <= values["center_gap_mm"] < float("inf"):
        raise ValueError("Gap must be finite and non-negative.")
    if keys - {"Normal", "Gradient"}:
        values["truss_chain"] = [k for k in ("Anisotropic", "Graded", "Shift", "Hierarchic",
                                               "Gradient", "Wall Layers") if k in keys]
