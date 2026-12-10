"""Resolve the dependent density or thickness for each DoE combination."""

from functools import lru_cache

import numpy as np

from services.tpms_morph_field import MORPH_MODE, MorphParameters, sample_morph_wall_distances
from services.wall_parameter_solver import build_calibration
from ui_components.density_thickness_pair_constants import DENSITY_THICKNESS_INPUT_SUFFIX


def density_pair_keys(mode):
    if mode == MORPH_MODE:
        return "morph_density", "morph_thickness"
    density = "cf_density" if mode == "Custom Field" else f"{mode}_dens"
    return density, f"{mode}{DENSITY_THICKNESS_INPUT_SUFFIX}"


def dependent_density_values(owner, fields, density_key, thickness_key, source, output_format):
    """Capture the workspace and derive a singleton dependent value for each row."""
    mode = owner.current_mode
    family = "lattice" if owner.current_main_tab == "lattice" else "tpms"
    geometry_fields = [field for field in fields if field[0] not in (density_key, thickness_key)
                       and not field[0].startswith(f"{MORPH_MODE}_sandwich_")] if mode == MORPH_MODE else []
    dependencies = [source]
    if mode == MORPH_MODE:
        dependencies.extend(field[0] for field in geometry_fields)
    elif mode == "Custom Field":
        dependencies.extend(("cf_cell", "Custom Field_custom_eq", "cf_params"))
    else:
        dependencies.extend((f"{mode}_cell", f"{mode}_type"))
    morph_distances = lru_cache(maxsize=8)(sample_morph_wall_distances)

    @lru_cache(maxsize=64)
    def compute(items):
        values = dict(zip(dependencies, items))
        number = float(values[source])
        by_density = source == density_key
        if mode == MORPH_MODE:
            from modules.tpms.morph_page import _collect_morph_geometry
            from ui_components.sample_batch_inputs import temporary_form_values

            with temporary_form_values(owner, geometry_fields, values, output_format):
                geometry = _collect_morph_geometry(owner)
            distances = morph_distances(MorphParameters.from_values({**geometry, "mesh": .2, "density": 30.}))
            result = (np.quantile(distances, number / 100) if by_density
                      else 100 * np.count_nonzero(distances <= number) / distances.size)
        elif mode == "Custom Field":
            result = _custom_density_pair(values, number, by_density)
        else:
            calibration = build_calibration(family, values[f"{mode}_type"])
            cell = values[f"{mode}_cell"]
            result = (calibration.density_to_thickness(number, cell) if by_density
                      else calibration.thickness_to_density(number, cell))
        return {thickness_key if by_density else density_key: float(result)}

    return lambda values: compute(tuple(values[key] for key in dependencies))


def _custom_density_pair(values, number, by_density):
    from core.libraries import evaluate_custom_equation, parse_custom_parameters
    from services.model_physical_thickness import physical_thickness_for_threshold, threshold_for_physical_thickness

    phase = np.linspace(0, 2 * np.pi, 32, endpoint=False)
    phase_grid = np.meshgrid(phase, phase, phase, indexing="ij")
    field = np.broadcast_to(evaluate_custom_equation(
        values["Custom Field_custom_eq"], *phase_grid, parse_custom_parameters(values["cf_params"])), (32, 32, 32))
    coordinates = tuple(axis * (values["cf_cell"] / (2 * np.pi)) for axis in phase_grid)
    mask = np.ones(field.shape, dtype=bool)
    absolute = np.abs(field)
    if by_density:
        return physical_thickness_for_threshold(field, mask, *coordinates, np.quantile(absolute, number / 100))
    threshold = threshold_for_physical_thickness(field, mask, *coordinates, number)
    return 100 * np.count_nonzero(absolute <= threshold) / absolute.size
