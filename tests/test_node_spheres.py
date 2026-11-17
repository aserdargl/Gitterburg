"""Physical junction geometry and generation-route regressions."""

from math import tau
from types import SimpleNamespace

import numpy as np
import pytest

from core.libraries import lattice_library
from services.lattice_node_catalog import lattice_junction_nodes, RESEARCH_GRAPH_FACTORIES
from services.node_sphere_constants import NODE_SPHERE_DIAMETER_KEY as DIAMETER
from services.node_sphere_constants import (
    NODE_JUNCTION_NONE, NODE_JUNCTION_OCTAHEDRON, NODE_JUNCTION_ROUNDED_CUBE,
    NODE_JUNCTION_SHAPE_KEY,
)
from services.node_sphere_field import union_node_spheres
from services.node_sphere_validation import validate_node_spheres
from services.preview_strategy import PreviewStrategy, resolve_preview_strategy


def request(**changes):
    """Return a small uniform solid lattice request."""
    return dict({"tpms": "BCC", "lattice_family": "lattice", "cell": 2.0,
                 "length": 2., "width": 2., "height": 2., "boundary": "Cuboid",
                 "density": 20., "mesh": 24, DIAMETER: 0.6}, **changes)


def test_diameter_is_physical_and_zero_is_identity():
    """Check radius at the BCC center and preservation of the disabled field."""
    points = np.array([[1., 1., 1.], [1.3, 1., 1.], [1.31, 1., 1.]])
    phase = tuple(points.T * tau / 2)
    source = np.ones(3, dtype=np.float64)
    np.testing.assert_allclose(union_node_spheres(source, request(), phase), [-.3, 0., .01], atol=1e-12)
    assert union_node_spheres(source, request(**{DIAMETER: 0.}), phase) is source


def test_selectable_junction_fields_use_one_physical_size():
    """Rounded cubes and octahedra must use the selected overall millimeter size."""
    points = np.array([[1., 1., 1.], [1.3, 1., 1.], [1.15, 1.15, 1.]])
    phase = tuple(points.T * tau / 2)
    source = np.ones(3, dtype=np.float64)
    cube = request(**{NODE_JUNCTION_SHAPE_KEY: NODE_JUNCTION_ROUNDED_CUBE})
    octahedron = request(**{NODE_JUNCTION_SHAPE_KEY: NODE_JUNCTION_OCTAHEDRON})
    np.testing.assert_allclose(union_node_spheres(source, cube, phase)[:2], [-.3, 0.], atol=1e-12)
    np.testing.assert_allclose(union_node_spheres(source, octahedron, phase), [-.3 / np.sqrt(3), 0., 0.], atol=1e-12)


def test_none_shape_disables_junction_geometry():
    """The explicit None option must preserve the original strut field."""
    source = np.ones(3)
    phase = tuple(np.ones((3, 3)))
    values = request(**{NODE_JUNCTION_SHAPE_KEY: NODE_JUNCTION_NONE})
    assert union_node_spheres(source, values, phase) is source


@pytest.mark.parametrize("name", ["BCC", "FCC", "Cubic", "Octet Truss", *RESEARCH_GRAPH_FACTORIES])
def test_nodes_are_on_the_actual_struts(name):
    """Every sphere center must coincide with its selected structure skeleton."""
    nodes = np.asarray(lattice_junction_nodes(name))
    assert len(nodes)
    distance = lattice_library(name, *(nodes.T * tau))
    assert np.max(distance) < 1e-6


def test_x_braced_intersections_include_cell_center():
    """Interior crossings must not be lost by collecting endpoints only."""
    assert (.5, .5, .5) in lattice_junction_nodes("X-Braced Cubic")
    assert len(lattice_junction_nodes("FCC")) == 4


def test_anisotropic_metric_keeps_spherical_radius():
    """Unequal cell axes must move centers without stretching spheres."""
    values = request(cell_x=2., cell_y=4., cell_z=6.)
    points = np.array([[1.3, 2., 3.], [1., 2.3, 3.], [1., 2., 3.3]])
    phase = tuple((points / [2., 4., 6.] * tau).T)
    np.testing.assert_allclose(union_node_spheres(np.ones(3), values, phase), 0., atol=1e-12)


def test_mesh_preview_required_and_invalid_values_rejected():
    """Beam-only preview must not silently omit junction spheres."""
    assert resolve_preview_strategy("Normal", request()) == PreviewStrategy.MESH
    for diameter in (-1., float("nan"), float("inf")):
        assert not validate_node_spheres("Normal", request(**{DIAMETER: diameter})).is_success
    assert not validate_node_spheres("Shift", request()).is_success
    assert not validate_node_spheres("Normal", request(**{NODE_JUNCTION_SHAPE_KEY: "Pyramid"})).is_success
    assert validate_node_spheres("Normal", request()).is_success


@pytest.mark.parametrize("shape", ["Sphere", NODE_JUNCTION_ROUNDED_CUBE, NODE_JUNCTION_OCTAHEDRON])
def test_native_cad_junction_primitives_are_valid(shape):
    """Every dropdown shape must have a positive native CAD solid."""
    from services.cad_geometry_operations import solid_volume
    from services.cad_junction_shape import cad_junction_shape
    assert solid_volume(cad_junction_shape((0., 0., 0.), 1., shape)) > 0.


def test_streamed_and_regular_union_match_and_clip_boundary():
    """Both extraction paths must apply the same union before boundary clipping."""
    from services.model_mesh_extractor import _base_signed_field
    from services.model_slab_pipeline import _signed_field
    phase = np.meshgrid(*([np.linspace(0., tau, 13)] * 3), indexing="ij")
    field = lattice_library("BCC", *phase)
    boundary = np.full(field.shape, -1.)
    boundary[0] = .1
    values = request()
    data = SimpleNamespace(values=values, signed_field_override=None, field_values=field,
                           thickness_field=.15, boundary_field=boundary, lattice_phase_coordinates=phase)
    grid = SimpleNamespace(x_grid=phase[0], y_grid=phase[1], z_grid=phase[2], boundary_field=boundary)
    regular = _base_signed_field(data)
    np.testing.assert_allclose(_signed_field(field, .15, None, grid, values), regular)
    assert np.all(regular[0] >= .1 - 1e-7)


def test_real_generation_increases_volume_and_keeps_strut_thickness():
    """A generated mesh must include the added material and report its volume."""
    from services.model_service import generate_model
    base = request(**{DIAMETER: 0.}, thickness_control_mode="thickness", field_thickness=.16)
    plain = generate_model("Normal", base, mesh_pts_override=24)
    reinforced = generate_model("Normal", {**base, DIAMETER: .8}, mesh_pts_override=24)
    assert reinforced.stats.solid_volume > plain.stats.solid_volume
    assert len(reinforced.faces) > 0
    spacing = 2. / (24 - 1)
    assert reinforced.vertices.min() >= -spacing
    assert reinforced.vertices.max() <= 2. + spacing


def test_union_preserves_struts_away_from_junctions():
    """Adding spheres must neither thin nor remove the existing strut material."""
    phase = np.meshgrid(*([np.linspace(0., tau, 17)] * 3), indexing="ij")
    original = lattice_library("BCC", *phase) - .2
    result = union_node_spheres(original, request(), phase)
    assert np.all(result <= original)
    np.testing.assert_allclose(result[4, 4, 4], original[4, 4, 4])


def test_streamed_generation_adds_spheres(monkeypatch):
    """Forced streamed extraction must retain added node material."""
    from services.model_service import generate_model
    from services.model_service_constants import STREAMED_GENERATION_REQUESTED_KEY
    monkeypatch.setattr("services.performance_runtime.current_generation_target_voxels", lambda: 2_000)
    base = request(**{DIAMETER: 0., STREAMED_GENERATION_REQUESTED_KEY: True},
                   thickness_control_mode="thickness", field_thickness=.16)
    models = []
    try:
        models.append(generate_model("Normal", base, mesh_pts_override=24))
        models.append(generate_model("Normal", {**base, DIAMETER: .8}, mesh_pts_override=24))
        assert all(model.profile["generation_blocks"] > 1 for model in models)
        assert all(tuple(model.profile["generation_grid_shape"]) == (24, 24, 24) for model in models)
        assert models[1].stats.solid_volume > models[0].stats.solid_volume
    finally:
        for model in models:
            for name in ("mesh_chunks", "solid_field_store", "raw_field_store", "threshold_field_store"):
                store = getattr(model, name, None)
                if hasattr(store, "close"):
                    store.close()


@pytest.mark.parametrize("shape", ["Sphere", NODE_JUNCTION_ROUNDED_CUBE, NODE_JUNCTION_OCTAHEDRON])
def test_native_cad_junctions_increase_volume(shape):
    """The CAD kernel must union every selectable junction shape."""
    from services.cad_production import generate_cad_model
    base = request(tpms="Cubic", thickness_control_mode="thickness", field_thickness=.16, **{DIAMETER: 0.})
    plain = generate_cad_model("Normal", base)
    reinforced = generate_cad_model("Normal", {**base, DIAMETER: .8, NODE_JUNCTION_SHAPE_KEY: shape})
    assert plain.is_success, plain.error
    assert reinforced.is_success, reinforced.error
    assert reinforced.value.stats.solid_volume > plain.value.stats.solid_volume

