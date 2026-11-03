"""Advanced assembly composition and gradient regression coverage."""

import numpy as np
from types import SimpleNamespace

from mode_catalog import SUB_TABS
from services.advanced_assembly_constants import (
    ADVANCED_GRADIENT_CONFIG_KEY,
    generation_mode,
)
from services.advanced_assembly_gradient import apply_advanced_gradients
from services.advanced_assembly_geometry import apply_assembly_stack, apply_attached_assembly_parts
from services.advanced_assembly_constants import ADVANCED_ASSEMBLY_PHYSICAL_KEY
from services.existing_hybrid_source import ExistingHybridSource
from services.existing_hybrid_source_constants import EXISTING_HYBRID_SOURCE_KEY
from services.merge_methods import MergeFieldState
from services.model_service import generate_model
from services.model_service_constants import CORE_LAYER_ENABLED_KEY, CORE_LAYER_COORDINATES_ENABLED_KEY
from main_ui import GitterburgApp


def test_advanced_is_the_last_lattice_and_tpms_sub_tab() -> None:
    """Advanced must remain the final staged-composition entry."""
    assert SUB_TABS["lattice"][-1] == "Advanced"
    assert SUB_TABS["tpms"][-1] == "Advanced"
    assert generation_mode("Advanced") == "Hybrid"
    assert generation_mode("Architecture Regions") == "Hybrid"


def test_assembly_can_extend_a_generated_normal_field() -> None:
    normal = {
        "length": 4.0, "width": 4.0, "height": 4.0, "mesh": 1.0,
        "cell": 2.0, "density": 30.0, "boundary": "Cuboid", "radius": 0.0,
        "tpms": "Gyroid", "lattice_family": "tpms",
    }
    base_model = generate_model("Normal", normal, mesh_pts_override=9)
    source = ExistingHybridSource.from_model(base_model, normal, "normal-1")
    values = source.apply_geometry_to(_generation_values({}))
    values[EXISTING_HYBRID_SOURCE_KEY] = source
    values["structures"][0]["family"] = "existing"
    result = generate_model("Hybrid", values, mesh_pts_override=9)
    assert result.faces.size > 0


def test_regions_reuse_unchanged_source_field() -> None:
    """Only a changed first region requires regeneration of the source field."""
    source = SimpleNamespace(base_values={
        "tpms": "Gyroid", "cell": 2.0, "density": 30.0,
        "thickness_control_mode": "density", "custom_enabled": False,
    })
    values = {"structures": [{
        "tpms": "Gyroid", "cell": 2.0, "density": 30.0,
        "thickness_control_mode": "density",
    }]}
    assert GitterburgApp._source_matches_first_region(source, values)
    values["structures"][0]["tpms"] = "Schwarz P"
    assert not GitterburgApp._source_matches_first_region(source, values)


def test_assembly_parts_keep_independent_sizes_and_extend_sample() -> None:
    values = _generation_values({})
    values.update({ADVANCED_ASSEMBLY_PHYSICAL_KEY: True, CORE_LAYER_ENABLED_KEY: True,
                   CORE_LAYER_COORDINATES_ENABLED_KEY: True, "merge_axis": "Z"})
    values["structures"][0].update({"length_x": 4.0, "width_y": 4.0, "height": 4.0,
                                     "center_x": 0.0, "center_y": 0.0, "center_z": 0.0})
    values["structures"][1].update({"length_x": 2.0, "width_y": 3.0, "height": 3.0,
                                     "center_x": 0.0, "center_y": 0.0, "center_z": 0.0})
    placed = apply_assembly_stack(values)
    assert [part["center_z"] for part in placed["structures"]] == [2.0, 5.5]
    assert placed["structures"][1]["length_x"] == 2.0
    result = generate_model("Hybrid", values, mesh_pts_override=15)
    assert result.faces.size > 0
    assert float(np.max(result.vertices[:, 2])) > 4.0


def test_attached_parts_follow_selected_parent_and_face() -> None:
    values = _generation_values({})
    values["structures"] = values["structures"][:1]
    values["merge_regions"] = []
    values["assembly_parts"] = [
        {**values["structures"][0], "name": "Right part", "length_x": 2.0,
         "width_y": 3.0, "height": 2.0, "attach_to": 0, "direction": "Right",
         "density": 55.0, "cell": 1.5},
        {**values["structures"][0], "name": "Upper part", "length_x": 1.0,
         "width_y": 1.0, "height": 2.0, "attach_to": 1, "direction": "Above",
         "density": 20.0, "cell": 1.0},
    ]
    placed = apply_attached_assembly_parts(values)
    assert [item["center_x"] for item in placed["structures"]] == [2.0, 5.0, 5.0]
    assert [item["center_z"] for item in placed["structures"]] == [2.0, 2.0, 4.0]
    assert [item["density"] for item in placed["structures"]] == [values["structures"][0]["density"], 55.0, 20.0]
    assert len(placed["merge_regions"]) == 2
    assert apply_attached_assembly_parts(placed) is placed
    model = generate_model("Hybrid", values, mesh_pts_override=13)
    assert model.faces.size > 0
    assert float(np.max(model.vertices[:, 0])) > 4.0


def test_attachment_directions_place_parts_on_each_face() -> None:
    values = _generation_values({})
    values["structures"] = values["structures"][:1]
    values["merge_regions"] = []
    expected = {"Right": (5.0, 2.0, 2.0), "Left": (-1.0, 2.0, 2.0),
                "Front": (2.0, 5.0, 2.0), "Back": (2.0, -1.0, 2.0),
                "Above": (2.0, 2.0, 5.0), "Below": (2.0, 2.0, -1.0)}
    for direction, center in expected.items():
        part = {**values["structures"][0], "length_x": 2.0, "width_y": 2.0,
                "height": 2.0, "attach_to": 0, "direction": direction}
        placed = apply_attached_assembly_parts({**values, "assembly_parts": [part]})
        assert tuple(placed["structures"][1][key] for key in ("center_x", "center_y", "center_z")) == center


def test_physical_assembly_resamples_generated_normal_source() -> None:
    normal = {
        "length": 4.0, "width": 4.0, "height": 4.0, "mesh": 1.0,
        "cell": 2.0, "density": 30.0, "boundary": "Cuboid", "radius": 0.0,
        "tpms": "Gyroid", "lattice_family": "tpms",
    }
    base = generate_model("Normal", normal, mesh_pts_override=9)
    source = ExistingHybridSource.from_model(base, normal, "normal-physical")
    values = _generation_values({})
    values.update({ADVANCED_ASSEMBLY_PHYSICAL_KEY: True, CORE_LAYER_ENABLED_KEY: True,
                   CORE_LAYER_COORDINATES_ENABLED_KEY: True, EXISTING_HYBRID_SOURCE_KEY: source})
    for part in values["structures"]:
        part.update({"length_x": 4.0, "width_y": 4.0, "height": 4.0,
                     "center_x": 0.0, "center_y": 0.0, "center_z": 0.0})
    values["structures"][0]["family"] = "existing"
    model = generate_model("Hybrid", values, mesh_pts_override=15)
    assert model.faces.size > 0
    assert float(np.max(model.vertices[:, 2])) > 4.0
    prepended = dict(values)
    prepended["merge_axis"] = "X"
    prepended["structures"] = [dict(values["structures"][1]), dict(values["structures"][0])]
    prepended["structures"][0]["length_x"] = 2.0
    side_model = generate_model("Hybrid", prepended, mesh_pts_override=15)
    assert side_model.faces.size > 0
    assert float(np.max(side_model.vertices[:, 0])) > 4.0


def test_whole_assembly_gradient_changes_each_part_pointwise() -> None:
    """Whole Assembly must grade every source field over global coordinates."""
    states, structures, axes, mask = _fixture("Whole Assembly")
    result = apply_advanced_gradients(states, structures, axes, mask, "Z")
    assert all(float(np.ptp(state.threshold)) > 0.0 for state in result)
    assert result[0].threshold[0, 0, 0] < result[0].threshold[0, 0, -1]


def test_selected_part_gradient_does_not_modify_other_parts() -> None:
    """Selected Part must leave unconfigured assembly members unchanged."""
    states, structures, axes, mask = _fixture("Selected Part")
    structures[1].pop(ADVANCED_GRADIENT_CONFIG_KEY)
    result = apply_advanced_gradients(states, structures, axes, mask, "Z")
    np.testing.assert_array_equal(result[1].threshold, states[1].threshold)
    assert float(np.ptp(result[0].threshold)) > 0.0


def test_advanced_gradient_reaches_hybrid_generation_engine() -> None:
    """The canonical Hybrid path must mesh an Advanced pointwise gradient."""
    config = _config("Whole Assembly")
    values = _generation_values(config)
    model = generate_model(generation_mode("Advanced"), values, mesh_pts_override=9)
    assert model.vertices.size > 0
    assert float(np.ptp(model.thickness_field)) > 0.0


def test_assembly_shared_gradient_overrides_part_density_inside_fixed_sample() -> None:
    """One Gradient definition controls every Hybrid region without resizing it."""
    config = {
        "gradient_mode": "density", "gradient_coord_system": "cartesian",
        "grad_x": False, "grad_y": False, "grad_z": True,
        "z_start": 20.0, "z_end": 80.0,
        "gradient_helical_enabled": False, "gradient_helical_soft": False,
        "gradient_profile_enabled": False,
    }
    values = _generation_values({})
    values.update(config)
    values.update({"assembly_hybrid_enabled": True, "assembly_gradient_enabled": True})
    values["structures"][0]["density"] = 10.0
    values["structures"][1]["density"] = 90.0
    for structure in values["structures"]:
        structure[ADVANCED_GRADIENT_CONFIG_KEY] = dict(config)
    model = generate_model("Hybrid", values, mesh_pts_override=11)
    assert model.faces.size > 0
    assert float(np.ptp(model.thickness_field)) > 0.0
    assert all(float(np.max(model.vertices[:, axis])) <= 4.1 for axis in range(3))


def test_assembly_cell_pitch_gradient_and_hybrid_share_one_envelope() -> None:
    """Cell pitch changes the shared grid while Hybrid keeps sample dimensions."""
    config = {
        "gradient_mode": "cell_pitch", "gradient_coord_system": "cartesian",
        "grad_x": False, "grad_y": False, "grad_z": True,
        "z_start": 3.0, "z_end": 9.0, "cp_density": 30.0,
    }
    values = _generation_values({})
    values.update(config)
    values.update({"assembly_hybrid_enabled": True, "assembly_gradient_enabled": True})
    for structure in values["structures"]:
        structure[ADVANCED_GRADIENT_CONFIG_KEY] = dict(config)
    model = generate_model("Hybrid", values, mesh_pts_override=11)
    assert model.faces.size > 0
    assert all(float(np.max(model.vertices[:, axis])) <= 4.1 for axis in range(3))


def test_cell_pitch_gradient_keeps_attached_part_grid_aligned() -> None:
    """Variable pitch generation uses the expanded physical volume bounds."""
    config = {
        "gradient_mode": "cell_pitch", "gradient_coord_system": "cartesian",
        "grad_x": False, "grad_y": False, "grad_z": True,
        "z_start": 2.0, "z_end": 3.0, "cp_density": 30.0,
    }
    values = _generation_values({})
    values.update(config)
    values.update({"assembly_hybrid_enabled": True, "assembly_gradient_enabled": True})
    values["structures"][0][ADVANCED_GRADIENT_CONFIG_KEY] = dict(config)
    values["assembly_parts"] = [{
        "name": "Left part", "family": "tpms", "tpms": "Gyroid", "density": 40.0,
        "cell": 1.0, "length_x": 2.0, "width_y": 4.0, "height": 4.0,
        "attach_to": 0, "direction": "Left",
    }]
    model = generate_model("Hybrid", values, mesh_pts_override=11)
    assert model.faces.size > 0
    assert float(np.min(model.vertices[:, 0])) < 0.0


def test_assembly_spatial_profile_reaches_hybrid_regions() -> None:
    """The Assembly path accepts the same spatial profile as Gradient mode."""
    config = {
        "gradient_mode": "density", "gradient_coord_system": "cartesian",
        "gradient_profile_enabled": True, "gradient_profile_axis": "z",
        "gradient_profile_points": [
            {"position": 0.0, "density": 20.0},
            {"position": 4.0, "density": 80.0},
        ],
    }
    values = _generation_values({})
    values.update(config)
    values.update({"assembly_hybrid_enabled": True, "assembly_gradient_enabled": True})
    for structure in values["structures"]:
        structure[ADVANCED_GRADIENT_CONFIG_KEY] = dict(config)
    model = generate_model("Hybrid", values, mesh_pts_override=11)
    assert model.faces.size > 0
    assert float(np.ptp(model.thickness_field)) > 0.0


def _fixture(scope: str):
    shape = (5, 5, 9)
    raw = np.broadcast_to(np.linspace(-1.0, 1.0, shape[2]), shape).copy()
    states = [_state(raw, 0.1, "S1"), _state(raw, 0.2, "S2")]
    config = _config(scope)
    structures = [{"density": 30.0, ADVANCED_GRADIENT_CONFIG_KEY: config} for _ in states]
    axes = np.meshgrid(*(np.linspace(0.0, 1.0, n) for n in shape), indexing="ij")
    return states, structures, tuple(axes), np.ones(shape, dtype=bool)


def _state(raw: np.ndarray, threshold: float, name: str) -> MergeFieldState:
    field = np.full(raw.shape, threshold, dtype=np.float32)
    return MergeFieldState(name, "tpms", raw.astype(np.float32), field, np.abs(raw) - field)


def _config(scope: str) -> dict:
    return {
        "advanced_gradient_axis": "z", "advanced_gradient_scope": scope,
        "advanced_gradient_start": 20.0, "advanced_gradient_middle": 50.0,
        "advanced_gradient_end": 80.0,
    }


def _generation_values(config: dict) -> dict:
    def structure(name, tpms):
        return {
            "name": name, "family": "tpms", "tpms": tpms, "density": 30.0,
            "thickness_control_mode": "density", "field_thickness": 1.0,
            ADVANCED_GRADIENT_CONFIG_KEY: dict(config),
        }

    return {
        "length": 4.0, "width": 4.0, "height": 4.0, "mesh": 1.0,
        "cell": 2.0, "density": 30.0, "boundary": "Cuboid", "radius": 0.0,
        "merge_axis": "X", "merge_regions": [{"method": "smoothstep"}],
        "structures": [structure("S1", "Gyroid"), structure("S2", "Schwarz P")],
    }
