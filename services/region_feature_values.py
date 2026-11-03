"""Map Region Studio feature settings onto the shared model generators."""

from services.region_project_domain import RegionRecipe


FEATURE_MODES = ("Normal", "Gradient", "Hybrid")
FEATURE_AXES = ("X", "Y", "Z")


def region_feature_values(recipe: RegionRecipe, values: dict) -> tuple[str, dict]:
    """Return the model mode and values for one imported CAD region."""
    mode = str(recipe.feature_mode or "Normal")
    if mode not in FEATURE_MODES:
        raise ValueError(f"Unsupported CAD region feature: {mode}")
    if mode == "Normal":
        return mode, values
    if recipe.family not in {"tpms", "lattice"}:
        raise ValueError(f"{mode} requires a TPMS or Truss Lattice region.")
    if mode == "Gradient":
        axis = _axis(recipe.gradient_axis)
        values.update({
            "gradient_mode": "density",
            "gradient_coord_system": "cartesian",
            "thickness_control_mode": "density",
            **{f"grad_{key.lower()}": key == axis for key in FEATURE_AXES},
            f"{axis.lower()}_start": float(recipe.gradient_start),
            f"{axis.lower()}_end": float(recipe.gradient_end),
        })
        if recipe.gradient_middle is not None:
            values[f"{axis.lower()}_middle"] = float(recipe.gradient_middle)
        return mode, values
    values.update({
        "merge_axis": _axis(recipe.hybrid_axis),
        "structures": [
            {"name": "S1", "family": recipe.family, "tpms": recipe.structure,
             "cell": float(recipe.cell), "density": float(recipe.density),
             "thickness_control_mode": recipe.thickness_control_mode,
             "field_thickness": float(recipe.field_thickness)},
            {"name": "S2", "family": recipe.hybrid_family,
             "tpms": recipe.hybrid_structure, "cell": float(recipe.hybrid_cell),
             "density": float(recipe.hybrid_density)},
        ],
        "merge_regions": [{"method": "smoothstep", "blend_width": float(recipe.hybrid_width)}],
    })
    return mode, values


def _axis(value: str) -> str:
    axis = str(value).upper()
    if axis not in FEATURE_AXES:
        raise ValueError(f"Unsupported CAD region axis: {value}")
    return axis
