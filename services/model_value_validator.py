from __future__ import annotations

from services.node_sphere_validation import validate_node_spheres
from services.sandwich_rounding_constants import SANDWICH_ROUNDING_KEY

from math import isfinite, pi, sqrt
from typing import Any

from services.advanced_porous_registry import ADVANCED_POROUS_MODES
from services.advanced_assembly_constants import ASSEMBLY_GRADIENT_ENABLED_KEY, ASSEMBLY_HYBRID_ENABLED_KEY, ASSEMBLY_PARTS_KEY
from services.gradient_spatial_profile import (
    spatial_profile_enabled,
    validate_spatial_profile,
)
from services.advanced_porous_connectivity_constants import (
    BUILD_DIRECTIONS,
    BUILD_DIRECTION_KEY,
    CONNECTIVITY_METHOD_KEY,
    CONNECTIVITY_METHODS,
    DEFAULT_BUILD_DIRECTION,
    DEFAULT_CONNECTIVITY_METHOD,
)
from services.advanced_porous_spinodal_constants import (
    DENSITY_KEY,
    EPSILON_KEY,
    GRID_SIZE_KEY,
    INITIAL_NOISE_KEY,
    ITERATION_COUNT_KEY,
    MOBILITY_KEY,
    MIN_GRID_SIZE,
    TIME_STEP_KEY,
)
from services.weierstrass_surfaces import WEIERSTRASS_IMPLICIT_MODE, WEIERSTRASS_PARAMETRIC_MODE
from services.weierstrass_repeat_constants import MAX_REPEAT_COUNT, MIN_REPEAT_COUNT, REPEAT_COUNT_KEYS
from services.model_service_constants import (
    CENTER_GAP_ENABLED_KEY,
    CENTER_GAP_MM_KEY,
    CORE_LAYER_BOUNDARY_MAX,
    CORE_LAYER_BOUNDARY_MIN,
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_ENABLED_KEY,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_HEIGHT_Z_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_RANGE_FROM_KEY,
    CORE_LAYER_RANGE_TO_KEY,
    CORE_LAYER_SUBTRACT_ENABLED_KEY,
    CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY,
    CORE_LAYER_VOLUME_BOX,
    CORE_LAYER_VOLUME_CYLINDER,
    CORE_LAYER_VOLUME_SHAPE_KEY,
    CORE_LAYER_VOLUME_SPHERE,
    CORE_LAYER_WIDTH_Y_KEY,
    CORE_LAYERS_MODE,
    FIELD_THICKNESS_KEY,
    FDM_ENABLED_KEY,
    FDM_LAYER_THICKNESS_ENABLED_KEY,
    FDM_LAYER_THICKNESS_KEY,
    FDM_NOZZLE_DIAMETER_ENABLED_KEY,
    FDM_NOZZLE_DIAMETER_KEY,
    FUSION_SEQUENTIAL_MODES,
    PLATE_MODES,
    THICKNESS_CONTROL_MODE,
    THICKNESS_CONTROL_MODE_KEY,
)


BOUNDARY_LAYER_SIDE_KEYS = ("xmin", "xmax", "ymin", "ymax", "zmin", "zmax", "radial", "sphere")
CUBOID_BOUNDARY_SIDE_KEYS = ("xmin", "xmax", "ymin", "ymax", "zmin", "zmax")
CYLINDRICAL_BOUNDARY_SIDE_KEYS = ("radial", "zmin", "zmax")
SPHERICAL_BOUNDARY = "Spherical"
CYLINDRICAL_BOUNDARY = "Cylindrical"
CUBOID_BOUNDARY = "Cuboid"
GRADIENT_MODE = "Gradient"
HYBRID_MODE = "Hybrid"
CELL_PITCH_GRADIENT_MODE = "cell_pitch"
FUSION_MODES = FUSION_SEQUENTIAL_MODES | {"Fusion", "Fusion Studio"}


def validate_model_values(mode: str, values: dict[str, Any]) -> None:
    """Validate model generation input values before field generation."""
    sphere_result = validate_node_spheres(mode, values)
    if not sphere_result.is_success:
        raise ValueError(sphere_result.error)
    if mode in PLATE_MODES:
        _validate_plate_values(mode, values)
        return
    if mode in ADVANCED_POROUS_MODES:
        _validate_advanced_porous_values(mode, values)
        return
    _validate_implicit_values(mode, values)


def normalized_boundary_layer_sides(values: dict[str, Any], boundary_type: str) -> dict[str, bool]:
    """Return normalized boundary layer side selections for a boundary type."""
    raw = values.get("boundary_layer_sides", {}) or {}
    sides = {key: bool(raw.get(key, False)) for key in BOUNDARY_LAYER_SIDE_KEYS}
    boundary_name = str(boundary_type or CUBOID_BOUNDARY)
    if boundary_name == SPHERICAL_BOUNDARY:
        return _normalized_spherical_sides(sides, raw)
    if boundary_name == CYLINDRICAL_BOUNDARY:
        return _normalized_cylindrical_sides(sides)
    return _normalized_cuboid_sides(sides)


def _validate_plate_values(mode: str, values: dict[str, Any]) -> None:
    _validate_positive_fields(_plate_positive_fields(values))
    _validate_common_feature_values(values)
    _validate_pattern_repeat(values)
    if mode == "Waffle Slabs":
        _validate_waffle_values(values)
    elif mode == "Folded Plate Structures":
        _validate_folded_plate_values(values)
    elif mode == "Shell Structures":
        _validate_shell_values(values)


def _validate_advanced_porous_values(mode: str, values: dict[str, Any]) -> None:
    _validate_positive_fields(_base_positive_fields(values))
    _validate_sandwich_values(values)
    _validate_fdm_values(values)
    _validate_wall_layer_values(values)
    _validate_density(values.get("density", 0), "Relative density")
    _validate_non_cuboid_radius(values)
    _validate_advanced_porous_mode_values(mode, values)


def _validate_implicit_values(mode: str, values: dict[str, Any]) -> None:
    _validate_positive_fields(_implicit_positive_fields(mode, values))
    _validate_common_feature_values(values)
    _validate_density_rules(mode, values)
    _validate_non_cuboid_radius(values)
    _validate_mode_specific_values(mode, values)
    _validate_fusion_values(mode, values)


def _validate_common_feature_values(values: dict[str, Any]) -> None:
    _validate_sandwich_values(values)
    _validate_fdm_values(values)
    _validate_wall_layer_values(values)
    _validate_boundary_layer_values(values)
    if values.get(CENTER_GAP_ENABLED_KEY) and float(values.get(CENTER_GAP_MM_KEY, 0.0) or 0.0) < 0.0:
        raise ValueError("Gap must be zero or greater.")


def _base_positive_fields(values: dict[str, Any]) -> dict[str, float]:
    return {
        "Sample Length": values["length"],
        "Sample Width": values["width"],
        "Sample Height": values["height"],
        "Mesh Spacing": values["mesh"],
    }


def _plate_positive_fields(values: dict[str, Any]) -> dict[str, float]:
    fields = _base_positive_fields(values)
    fields["Plate Thickness"] = values["plate_thickness"]
    return fields


def _implicit_positive_fields(mode: str, values: dict[str, Any]) -> dict[str, float]:
    fields = _base_positive_fields(values)
    fields.update(_mode_positive_fields(mode, values))
    return fields


def _mode_positive_fields(mode: str, values: dict[str, Any]) -> dict[str, float]:
    if mode == "Anisotropic":
        return _anisotropic_positive_fields(values)
    if mode in {"Voronoi Cell", "Advanced Voronoi"}:
        return _voronoi_positive_fields(mode, values)
    if mode == "Stochastic Foam":
        return {"Feature Size": values["cell"], "Smoothing Sigma": values["foam_sigma"]}
    if mode == "Graded":
        return _graded_positive_fields(values)
    return {"Unit Cell Size": values["cell"]}


def _anisotropic_positive_fields(values: dict[str, Any]) -> dict[str, float]:
    return {
        "Unit Cell Size X": values["cell_x"],
        "Unit Cell Size Y": values["cell_y"],
        "Unit Cell Size Z": values["cell_z"],
    }


def _voronoi_positive_fields(mode: str, values: dict[str, Any]) -> dict[str, float]:
    fields = {"Feature Size": values["cell"], "Seed Count": values["seed_count"]}
    if mode == "Advanced Voronoi":
        fields["Centroidal Iterations"] = max(values.get("centroidal_iterations", 0), 0)
    return fields


def _graded_positive_fields(values: dict[str, Any]) -> dict[str, float]:
    return {
        "X Start": values["gr_xs"],
        "X End": values["gr_xe"],
        "Y Start": values["gr_ys"],
        "Y End": values["gr_ye"],
        "Z Start": values["gr_zs"],
        "Z End": values["gr_ze"],
    }


def _validate_positive_fields(fields: dict[str, float]) -> None:
    for label, number in fields.items():
        if number <= 0:
            raise ValueError(f"{label} must be greater than 0.")


def _validate_sandwich_values(values: dict[str, Any]) -> None:
    if not values.get("sandwich_enabled"):
        return
    rounding = float(values.get(SANDWICH_ROUNDING_KEY, 0.0))
    if not isfinite(rounding) or rounding < 0.0:
        raise ValueError("Sandwich rounding radius must be finite and non-negative.")
    thickness = float(values.get("sandwich_thickness", 0.0))
    if thickness <= 0:
        raise ValueError("Sandwich panel thickness must be greater than 0.")
    from services.sandwich_axis import axis_value, normalized_sandwich_axis

    dimensions = (values.get("length", 0.0), values.get("width", 0.0), values.get("height", 0.0))
    from services.sandwich_dimensions import panel_dimension_problem
    problem = panel_dimension_problem(dimensions, values, normalized_sandwich_axis(values))
    if problem:
        raise ValueError(problem)
    if thickness > float(axis_value(dimensions, normalized_sandwich_axis(values))):
        raise ValueError("Sandwich panel thickness cannot exceed the selected sample dimension.")


def _validate_fdm_values(values: dict[str, Any]) -> None:
    if not values.get(FDM_ENABLED_KEY):
        return
    _validate_fdm_positive(FDM_LAYER_THICKNESS_ENABLED_KEY, FDM_LAYER_THICKNESS_KEY, "Layer thickness", values)
    _validate_fdm_positive(FDM_NOZZLE_DIAMETER_ENABLED_KEY, FDM_NOZZLE_DIAMETER_KEY, "Nozzle diameter", values)


def _validate_fdm_positive(enabled_key: str, value_key: str, label: str, values: dict[str, Any]) -> None:
    if values.get(enabled_key) and float(values.get(value_key, 0.0) or 0.0) <= 0.0:
        raise ValueError(f"{label} must be greater than 0.")


def _validate_wall_layer_values(values: dict[str, Any]) -> None:
    if not values.get("wall_layers_enabled"):
        return
    thickness = float(values.get("wall_layer_thickness", 0.0) or 0.0)
    if thickness <= 0.0:
        raise ValueError("Wall layer thickness must be greater than 0.")
    count = int(values.get("wall_layer_count", 0) or 0)
    if count < 1:
        raise ValueError("Wall layer count must be at least 1.")


def _validate_boundary_layer_values(values: dict[str, Any]) -> None:
    if not values.get("boundary_layers_enabled"):
        return
    thickness = float(values.get("boundary_layer_thickness", 0.0) or 0.0)
    if thickness <= 0.0:
        raise ValueError("Boundary layer thickness must be greater than 0.")
    if not _has_selected_boundary_layer_side(values):
        raise ValueError("Select at least one boundary layer side.")


def _has_selected_boundary_layer_side(values: dict[str, Any]) -> bool:
    boundary = str(values.get("boundary", CUBOID_BOUNDARY))
    sides = normalized_boundary_layer_sides(values, boundary)
    if boundary == SPHERICAL_BOUNDARY:
        return bool(sides["sphere"])
    if boundary == CYLINDRICAL_BOUNDARY:
        return any(bool(sides[key]) for key in CYLINDRICAL_BOUNDARY_SIDE_KEYS)
    return any(bool(sides[key]) for key in CUBOID_BOUNDARY_SIDE_KEYS)


def _validate_pattern_repeat(values: dict[str, Any]) -> None:
    if values.get("pattern_repeat_x", 1) < 1 or values.get("pattern_repeat_y", 1) < 1:
        raise ValueError("Pattern repeat counts must be at least 1.")


def _validate_waffle_values(values: dict[str, Any]) -> None:
    if values["rib_width"] <= 0 or values["rib_depth"] <= 0:
        raise ValueError("Rib width and rib depth must be greater than 0.")
    if values["spacing_x"] <= values["rib_width"] or values["spacing_y"] <= values["rib_width"]:
        raise ValueError("Rib spacing must be greater than rib width.")
    if values["plate_thickness"] + values["rib_depth"] > values["height"]:
        raise ValueError("Top slab thickness plus rib depth must fit within sample height.")


def _validate_folded_plate_values(values: dict[str, Any]) -> None:
    if values["fold_count"] < 1:
        raise ValueError("Fold count must be at least 1.")
    if values["fold_amplitude"] <= 0:
        raise ValueError("Fold amplitude must be greater than 0.")


def _validate_shell_values(values: dict[str, Any]) -> None:
    if values["shell_rise"] <= 0:
        raise ValueError("Shell rise must be greater than 0.")


def _validate_advanced_porous_mode_values(mode: str, values: dict[str, Any]) -> None:
    if mode == "Reaction-Diffusion":
        _validate_reaction_diffusion_values(values)
    if mode == "Wang Tile":
        _validate_wang_tile_values(values)
    if mode == "Stochastic Reconstruction":
        _validate_stochastic_reconstruction_values(values)
    if mode == "Spinodal / Cahn-Hilliard":
        _validate_spinodal_values(values)


def _validate_reaction_diffusion_values(values: dict[str, Any]) -> None:
    if values.get("du", 0) <= 0 or values.get("dv", 0) <= 0:
        raise ValueError("Diffusion coefficients must be greater than 0.")
    if values.get("time_step", 0) <= 0 or values.get("iteration_count", 0) <= 0:
        raise ValueError("Time step and iteration count must be greater than 0.")


def _validate_wang_tile_values(values: dict[str, Any]) -> None:
    if values.get("tile_size", 0) <= 1 or values.get("grid_tile_count", 0) <= 1:
        raise ValueError("Tile size and grid tile count must be greater than 1.")


def _validate_stochastic_reconstruction_values(values: dict[str, Any]) -> None:
    if values.get("target_pore_size", 0) <= 0 or values.get("iteration_count", 0) <= 0:
        raise ValueError("Target pore size and iteration count must be greater than 0.")


def _validate_spinodal_values(values: dict[str, Any]) -> None:
    _validate_finite_spinodal_values(values)
    if values.get(MOBILITY_KEY, 0) <= 0 or values.get(EPSILON_KEY, 0) <= 0:
        raise ValueError("Mobility and epsilon must be greater than 0.")
    if values.get(TIME_STEP_KEY, 0) <= 0 or values.get(ITERATION_COUNT_KEY, 0) <= 0:
        raise ValueError("dt and iteration count must be greater than 0.")
    if values.get(INITIAL_NOISE_KEY, 0) <= 0:
        raise ValueError("Initial noise must be greater than 0.")
    _validate_spinodal_print_settings(values)
    _validate_spinodal_region(values)


def _validate_spinodal_print_settings(values: dict[str, Any]) -> None:
    method = values.get(CONNECTIVITY_METHOD_KEY, DEFAULT_CONNECTIVITY_METHOD)
    direction = values.get(BUILD_DIRECTION_KEY, DEFAULT_BUILD_DIRECTION)
    if method not in CONNECTIVITY_METHODS:
        raise ValueError("Select a valid Spinodal print-connectivity method.")
    if direction not in BUILD_DIRECTIONS:
        raise ValueError("Select a valid Spinodal build direction.")


def _validate_finite_spinodal_values(values: dict[str, Any]) -> None:
    keys = (MOBILITY_KEY, EPSILON_KEY, TIME_STEP_KEY, ITERATION_COUNT_KEY, INITIAL_NOISE_KEY, DENSITY_KEY)
    if not all(isfinite(float(values.get(key, 0))) for key in keys):
        raise ValueError("Cahn-Hilliard parameters must be finite numbers.")


def _validate_spinodal_region(values: dict[str, Any]) -> None:
    density_fraction = float(values[DENSITY_KEY]) / 100.0
    phase_mean = 2.0 * density_fraction - 1.0
    curvature = 1.0 - 3.0 * phase_mean ** 2
    if curvature <= 0.0:
        raise ValueError("Relative density is outside the symmetric Cahn-Hilliard spinodal region (21.2% to 78.8%).")
    grid_size = max(float(values.get(GRID_SIZE_KEY, MIN_GRID_SIZE)), MIN_GRID_SIZE)
    maximum_epsilon = grid_size * sqrt(curvature) / (2.0 * pi)
    if float(values[EPSILON_KEY]) >= maximum_epsilon:
        raise ValueError(f"Epsilon must be below {maximum_epsilon:.3f} vox for an unstable spinodal mode on this grid.")


def _validate_density_rules(mode: str, values: dict[str, Any]) -> None:
    if mode == GRADIENT_MODE and values.get("gradient_mode") == CELL_PITCH_GRADIENT_MODE:
        _validate_cell_pitch_gradient_values(values)
    elif mode == GRADIENT_MODE:
        _validate_density_gradient_values(values)
    elif mode != HYBRID_MODE:
        _validate_density_or_thickness(values)


def _validate_cell_pitch_gradient_values(values: dict[str, Any]) -> None:
    if values.get("gradient_coord_system", "cartesian") != "cartesian":
        raise ValueError("Cell Pitch mode is only available in Cartesian coordinates.")
    _validate_active_gradient_directions(values)
    _validate_cell_pitch_axis_values(values)
    _validate_density(values.get("cp_density", 0), "Relative Density")


def _validate_density_gradient_values(values: dict[str, Any]) -> None:
    if spatial_profile_enabled(values):
        validate_spatial_profile(values)
        return
    active = _validate_density_gradient_axis_values(values)
    if not active:
        raise ValueError("Enable at least one gradient direction.")
    if values.get("gradient_helical_soft") and values.get("gradient_helical_softness", 0) <= 0:
        raise ValueError("Helical softness must be greater than 0.")


def _validate_active_gradient_directions(values: dict[str, Any]) -> None:
    if not any(values.get(f"grad_{axis}") for axis in ("x", "y", "z")):
        raise ValueError("Enable at least one gradient direction.")


def _validate_cell_pitch_axis_values(values: dict[str, Any]) -> None:
    for axis_key in ("x", "y", "z"):
        if values.get(f"grad_{axis_key}"):
            _validate_cell_pitch_axis_value(values, axis_key)


def _validate_cell_pitch_axis_value(values: dict[str, Any], axis_key: str) -> None:
    middle = values.get(f"{axis_key}_middle")
    if middle is not None and not 0 < middle < float("inf"):
        raise ValueError(f"Middle {axis_key.upper()} cell count must be finite and greater than 0.")
    for label, key in _axis_value_keys(axis_key, "cell count"):
        if values.get(key, 0) <= 0:
            raise ValueError(f"{label} must be greater than 0.")


def _validate_density_gradient_axis_values(values: dict[str, Any]) -> bool:
    active = False
    for axis_key in ("x", "y", "z"):
        if values.get(f"grad_{axis_key}"):
            active = True
            _validate_density_axis_value(values, axis_key)
    return active


def _validate_density_axis_value(values: dict[str, Any], axis_key: str) -> None:
    for label, key in _axis_value_keys(axis_key, ""):
        if not 0 < values.get(key, 0) < 100:
            raise ValueError(f"{label} density must be between 0 and 100.")
    middle = values.get(f"{axis_key}_middle")
    if middle is not None and not 0 < middle < 100:
        raise ValueError(f"Middle {axis_key.upper()} density must be between 0 and 100.")


def _axis_value_keys(axis_key: str, suffix: str) -> tuple[tuple[str, str], tuple[str, str]]:
    label_suffix = f" {suffix}" if suffix else ""
    upper_axis = axis_key.upper()
    return (
        (f"Start {upper_axis}{label_suffix}", f"{axis_key}_start"),
        (f"End {upper_axis}{label_suffix}", f"{axis_key}_end"),
    )


def _validate_density_or_thickness(values: dict[str, Any]) -> None:
    if str(values.get(THICKNESS_CONTROL_MODE_KEY, "density")) == THICKNESS_CONTROL_MODE:
        _validate_field_thickness(values)
        return
    _validate_density(values.get("density", 0), "Relative density")


def _validate_field_thickness(values: dict[str, Any]) -> None:
    if float(values.get(FIELD_THICKNESS_KEY, 0.0) or 0.0) <= 0.0:
        raise ValueError("Thickness must be greater than 0.")


def _validate_density(density: float, label: str) -> None:
    if not 0 < density < 100:
        raise ValueError(f"{label} must be between 0 and 100.")


def _validate_non_cuboid_radius(values: dict[str, Any]) -> None:
    if values["boundary"] in {CYLINDRICAL_BOUNDARY, SPHERICAL_BOUNDARY} and values["radius"] <= 0:
        raise ValueError("Radius must be greater than 0 for non-cuboid boundaries.")


def _validate_mode_specific_values(mode: str, values: dict[str, Any]) -> None:
    if mode == "Shift" and abs(values.get("shift_angle", 0)) >= 89.0:
        raise ValueError("Shift angle must stay below 89 degrees.")
    if mode == "Hierarchic":
        _validate_hierarchic_values(values)
    if mode == "Advanced Voronoi" and values.get("weight_scale", 0) < 0:
        raise ValueError("Weight Scale must be 0 or greater.")
    if mode == "Custom Field" and not values.get("custom_equation", "").strip():
        raise ValueError("Enter a custom equation first.")
    if mode == WEIERSTRASS_IMPLICIT_MODE and not values.get("custom_equation", "").strip():
        raise ValueError("Enter a Weierstrass implicit equation first.")
    if mode in {WEIERSTRASS_PARAMETRIC_MODE, WEIERSTRASS_IMPLICIT_MODE}:
        _validate_weierstrass_values(mode, values)


def _validate_weierstrass_values(mode: str, values: dict[str, Any]) -> None:
    if float(values.get("surface_thickness", 0.0)) <= 0.0:
        raise ValueError("Surface half-width must be greater than 0.")
    _validate_weierstrass_repeat_counts(values)
    if mode != WEIERSTRASS_PARAMETRIC_MODE:
        return
    if float(values.get("parameter_min", 0.0)) >= float(values.get("parameter_max", 0.0)):
        raise ValueError("Parameter From must be less than Parameter To.")
    if int(values.get("parameter_samples", 0)) < 8:
        raise ValueError("Parameter Samples must be at least 8.")


def _validate_weierstrass_repeat_counts(values: dict[str, Any]) -> None:
    counts = [float(values.get(key, MIN_REPEAT_COUNT)) for key in REPEAT_COUNT_KEYS]
    if any(not count.is_integer() for count in counts):
        raise ValueError("Weierstrass repeat counts must be whole numbers.")
    if any(not MIN_REPEAT_COUNT <= count <= MAX_REPEAT_COUNT for count in counts):
        raise ValueError(f"Weierstrass repeat counts must be between {MIN_REPEAT_COUNT} and {MAX_REPEAT_COUNT}.")


def _validate_hierarchic_values(values: dict[str, Any]) -> None:
    if values.get("secondary_cell", 0) <= 0:
        raise ValueError("Secondary Cell Size must be greater than 0.")
    if not 0 <= values.get("blend_ratio", 0) <= 1:
        raise ValueError("Blend Strength must be between 0 and 1.")


def _validate_fusion_values(mode: str, values: dict[str, Any]) -> None:
    if values.get(ASSEMBLY_HYBRID_ENABLED_KEY):
        _validate_hybrid_values(values)
        if values.get(ASSEMBLY_GRADIENT_ENABLED_KEY):
            (_validate_cell_pitch_gradient_values(values) if values.get("gradient_mode") == "cell_pitch"
             else _validate_density_gradient_values(values))
        merges = values.get("merge_regions", [])
        part_count = len(values.get(ASSEMBLY_PARTS_KEY) or [])
        configured = [region.get("boundary_position") for region in (merges[:-part_count] if part_count else merges)]
        if any(item is not None for item in configured):
            boundaries = [float(item) for item in configured if item is not None]
            if len(boundaries) != len(configured) or any(not 0 < item < 1 for item in boundaries) or any(
                left >= right for left, right in zip(boundaries, boundaries[1:])
            ):
                raise ValueError("Hybrid region boundaries must increase from 0 to 1.")
        return
    if mode == HYBRID_MODE:
        _validate_hybrid_values(values)
    if mode in FUSION_MODES:
        _validate_sequential_fusion_values(mode, values)


def _validate_hybrid_values(values: dict[str, Any]) -> None:
    structures = values.get("structures", [])
    merge_regions = values.get("merge_regions", [])
    _validate_region_counts(structures, merge_regions, "Set at least 2 structures and click Apply.", "Hybrid")
    _validate_hybrid_structures(structures, values)
    _validate_hybrid_merge_regions(merge_regions)


def _validate_hybrid_structures(structures: list[dict[str, Any]], values: dict[str, Any]) -> None:
    for index, region in enumerate(structures, start=1):
        _validate_sequential_structure_values(index, region, values)


def _validate_hybrid_merge_regions(merge_regions: list[dict[str, Any]]) -> None:
    for index, merge in enumerate(merge_regions, start=1):
        if not str(merge.get("method", "")).strip():
            raise ValueError(f"Merge Region {index} must define a merge method.")


def _validate_sequential_fusion_values(mode: str, values: dict[str, Any]) -> None:
    structures = values.get("structures", [])
    merge_regions = values.get("merge_regions", [])
    _validate_region_counts(structures, merge_regions, "Fusion requires at least 2 structures.", "Fusion")
    for index, structure in enumerate(structures, start=1):
        _validate_sequential_structure_values(index, structure, values)
    if mode == CORE_LAYERS_MODE or values.get(CORE_LAYER_ENABLED_KEY):
        _validate_core_layer_values(structures, merge_regions)


def _validate_sequential_structure_values(index: int, structure: dict[str, Any], values: dict[str, Any]) -> None:
    cell = float(structure.get("cell", values.get("cell", 0.0)) or 0.0)
    if cell <= 0.0:
        raise ValueError(f"Structure {index} cell must be greater than 0.")
    if str(structure.get(THICKNESS_CONTROL_MODE_KEY, "density")) == THICKNESS_CONTROL_MODE:
        _validate_structure_thickness(index, structure)
        return
    _validate_density(float(structure.get("density", 30)), f"Structure {index} density")


def _validate_structure_thickness(index: int, structure: dict[str, Any]) -> None:
    thickness = float(structure.get(FIELD_THICKNESS_KEY, 0.0) or 0.0)
    if thickness <= 0.0:
        raise ValueError(f"Structure {index} thickness must be greater than 0.")


def _validate_core_layer_values(structures: list[dict[str, Any]], merge_regions: list[dict[str, Any]]) -> None:
    if all(CORE_LAYER_CENTER_X_KEY in structure for structure in structures):
        _validate_physical_core_layer_volumes(structures)
        return
    if all(CORE_LAYER_RANGE_FROM_KEY in structure for structure in structures):
        _validate_physical_core_layer_ranges(structures)
        return
    _validate_core_layer_boundaries(merge_regions)


def _validate_core_layer_boundaries(merge_regions: list[dict[str, Any]]) -> None:
    previous = CORE_LAYER_BOUNDARY_MIN
    for index, merge in enumerate(merge_regions, start=1):
        boundary = float(merge.get("boundary_position", 0.0))
        if not CORE_LAYER_BOUNDARY_MIN <= boundary <= CORE_LAYER_BOUNDARY_MAX:
            raise ValueError(
                f"Layer boundary {index} must be between {CORE_LAYER_BOUNDARY_MIN} and {CORE_LAYER_BOUNDARY_MAX}."
            )
        if index > 1 and boundary <= previous:
            raise ValueError("Core layer boundaries must increase from core to shell.")
        previous = boundary


def _validate_physical_core_layer_ranges(structures: list[dict[str, Any]]) -> None:
    previous_to = None
    for index, structure in enumerate(structures, start=1):
        from_value = float(structure.get(CORE_LAYER_RANGE_FROM_KEY, 0.0) or 0.0)
        to_value = float(structure.get(CORE_LAYER_RANGE_TO_KEY, 0.0) or 0.0)
        height_value = float(structure.get(CORE_LAYER_HEIGHT_Z_KEY, 0.0) or 0.0)
        _validate_core_layer_range(index, from_value, to_value, height_value, previous_to)
        previous_to = to_value


def _validate_core_layer_range(index: int, from_value: float, to_value: float, height_value: float, previous_to: float | None) -> None:
    if from_value < 0.0 or to_value <= from_value:
        raise ValueError(f"Structure {index} range must increase in millimeters.")
    if height_value <= 0.0:
        raise ValueError(f"Structure {index} Z height must be greater than 0.")
    if previous_to is not None and abs(from_value - previous_to) > 1e-6:
        raise ValueError("Core layer From values must match the previous To value.")


def _validate_physical_core_layer_volumes(structures: list[dict[str, Any]]) -> None:
    for index, structure in enumerate(structures, start=1):
        _validate_core_layer_box_size(index, structure, "")
        if bool(structure.get(CORE_LAYER_SUBTRACT_ENABLED_KEY, False)):
            _validate_core_layer_box_size(index, structure, "subtract_")


def _validate_core_layer_box_size(index: int, structure: dict[str, Any], prefix: str) -> None:
    shape = _core_layer_volume_shape(structure, prefix)
    length = _core_layer_box_value(structure, f"{prefix}{CORE_LAYER_LENGTH_X_KEY}")
    width = _core_layer_box_value(structure, f"{prefix}{CORE_LAYER_WIDTH_Y_KEY}")
    height = _core_layer_box_value(structure, f"{prefix}{CORE_LAYER_HEIGHT_KEY}")
    if shape == CORE_LAYER_VOLUME_SPHERE:
        _validate_positive_core_size(index, prefix, "sphere diameter", length)
        return
    if shape == CORE_LAYER_VOLUME_CYLINDER:
        _validate_positive_core_size(index, prefix, "cylinder diameter", length)
        _validate_positive_core_size(index, prefix, "cylinder height", height)
        return
    if min(length, width, height) <= 0.0:
        label = "subtraction " if prefix else ""
        raise ValueError(f"Structure {index} {label}box dimensions must be greater than 0.")


def _validate_positive_core_size(index: int, prefix: str, label: str, value: float) -> None:
    if value <= 0.0:
        subtract = "subtraction " if prefix else ""
        raise ValueError(f"Structure {index} {subtract}{label} must be greater than 0.")


def _core_layer_volume_shape(structure: dict[str, Any], prefix: str) -> str:
    key = CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY if prefix else CORE_LAYER_VOLUME_SHAPE_KEY
    value = str(structure.get(key, CORE_LAYER_VOLUME_BOX) or CORE_LAYER_VOLUME_BOX)
    shapes = {CORE_LAYER_VOLUME_BOX, CORE_LAYER_VOLUME_CYLINDER, CORE_LAYER_VOLUME_SPHERE}
    return value if value in shapes else CORE_LAYER_VOLUME_BOX


def _core_layer_box_value(structure: dict[str, Any], key: str) -> float:
    return float(structure.get(key, 0.0) or 0.0)


def _validate_region_counts(
    structures: list[dict[str, Any]],
    merge_regions: list[dict[str, Any]],
    minimum_message: str,
    label: str,
) -> None:
    if len(structures) < 2:
        raise ValueError(minimum_message)
    if len(merge_regions) != len(structures) - 1:
        raise ValueError(f"{label} merge region count must be exactly N-1.")


def _normalized_spherical_sides(sides: dict[str, bool], raw: dict[str, Any]) -> dict[str, bool]:
    disabled = {key: False for key in sides}
    return {**disabled, "sphere": bool(sides["sphere"] or any(sides.values()) or not raw)}


def _normalized_cylindrical_sides(sides: dict[str, bool]) -> dict[str, bool]:
    normalized = {key: False for key in sides}
    normalized.update({key: sides[key] for key in CYLINDRICAL_BOUNDARY_SIDE_KEYS})
    if not any(normalized[key] for key in CYLINDRICAL_BOUNDARY_SIDE_KEYS):
        normalized["radial"] = True
    return normalized


def _normalized_cuboid_sides(sides: dict[str, bool]) -> dict[str, bool]:
    normalized = {key: sides[key] if key in CUBOID_BOUNDARY_SIDE_KEYS else False for key in sides}
    if not any(normalized[key] for key in CUBOID_BOUNDARY_SIDE_KEYS):
        normalized["zmin"] = True
        normalized["zmax"] = True
    return normalized
