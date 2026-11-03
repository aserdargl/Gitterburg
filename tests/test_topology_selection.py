"""Exact source selection, geometric grid mapping and boundary-condition regressions."""
from dataclasses import replace

import numpy as np
import pyvista as pv
import pytest

from services.import_geometry_constants import IMPORTED_CAD_FACE_ID_ARRAY
from services.topology_domain import prepare_topology_domain
from services.topology_models import TopologyRegion, TopologySettings
from services.topology_selection import TopologyPickGeometry, selected_grid_mask, selection_bounds, selection_geometry


@pytest.fixture
def source():
    return pv.Box(bounds=(0, 4, 0, 2, 0, 2)).triangulate().clean()


def vertex(source, position):
    return int(np.argmin(np.linalg.norm(source.points - position, axis=1)))


def region(method, **kwargs):
    return TopologyRegion("Force", (0, 1, 0, 1, 0, 1), selection=method, **kwargs)


def test_feature_edges_exclude_box_triangulation_diagonals(source):
    geometry = TopologyPickGeometry(source)
    assert geometry.edge_geometry.n_cells == 12
    for index in range(12):
        assert len(geometry.edge(index)) == 1


def test_circular_edge_selects_the_complete_ring():
    source = pv.Cylinder(direction=(0, 0, 1), resolution=24).triangulate().clean()
    geometry = TopologyPickGeometry(source)
    assert geometry.edge_geometry.n_cells == 48
    selected = geometry.edge(0)
    assert len(selected) == 24
    z = source.points[np.unique(selected), 2]
    assert np.ptp(z) == pytest.approx(0)


def test_smooth_objects_offer_mesh_edges():
    geometry = TopologyPickGeometry(pv.Sphere(theta_resolution=16, phi_resolution=16))
    assert geometry.edge_geometry.n_cells > 0
    assert len(geometry.edge(0)) == 1


def test_surface_selection_stops_at_box_corners(source):
    geometry = TopologyPickGeometry(source)
    selected = geometry.surface(0)
    assert len(selected) == 2
    assert geometry.surface(next(iter(selected))) == selected
    assert len({geometry.surface(i) for i in range(source.n_cells)}) == 6


def test_native_cad_face_identity_prevents_merging_coplanar_faces(source):
    source.cell_data[IMPORTED_CAD_FACE_ID_ARRAY] = np.arange(source.n_cells) + 1
    geometry = TopologyPickGeometry(source)
    assert geometry.surface(0) == frozenset({0})
    assert geometry.edge_geometry.n_cells == 18


@pytest.mark.parametrize("kind,value", [("Preserve", 1), ("Exclude", -1)])
def test_picked_regions_apply_to_design_cells(source, kind, value):
    selected = replace(region("Point", point_ids=(vertex(source, (4, 0, 0)),)), kind=kind)
    conditions = (TopologyRegion("Fixed", (0, 0.01, 0, 1, 0, 1)),
                  region("Point", point_ids=(vertex(source, (4, 2, 2)),)), selected)
    result = prepare_topology_domain(source, TopologySettings(resolution=8, volume_fraction=0.6), conditions)
    assert result.is_success, result.error
    nearest = np.argmin(np.linalg.norm(result.value.centers - (4, 0, 0), axis=1))
    assert result.value.passive[nearest] == value


def test_point_maps_to_one_boundary_node_with_total_force_preserved(source):
    point = vertex(source, (4, 2, 2))
    regions = (TopologyRegion("Fixed", (0, 0.01, 0, 1, 0, 1)), region("Point", point_ids=(point,)))
    result = prepare_topology_domain(source, TopologySettings(resolution=8, volume_fraction=0.6), regions)
    assert result.is_success, result.error
    force = result.value.force.reshape(-1, 3)
    assert np.count_nonzero(np.linalg.norm(force, axis=1)) == 1
    assert force.sum(axis=0) == pytest.approx((0, 0, -100))


def test_multiple_points_can_restrain_the_solid_without_a_box(source):
    fixed = tuple(vertex(source, point) for point in ((0, 0, 0), (0, 2, 0), (0, 0, 2)))
    regions = (replace(region("Point", point_ids=fixed), kind="Fixed"),
               region("Point", point_ids=(vertex(source, (4, 2, 2)),)))
    result = prepare_topology_domain(source, TopologySettings(resolution=8, volume_fraction=0.6), regions)
    assert result.is_success, result.error
    assert len(result.value.fixed) == 9


def test_single_fixed_point_reports_underconstraint(source):
    regions = (replace(region("Point", point_ids=(vertex(source, (0, 0, 0)),)), kind="Fixed"),
               region("Point", point_ids=(vertex(source, (4, 2, 2)),)))
    result = prepare_topology_domain(source, TopologySettings(resolution=8, volume_fraction=0.6), regions)
    assert not result.is_success and "noncollinear" in result.error


def test_line_load_maps_only_the_selected_edge(source):
    edge = (vertex(source, (4, 0, 2)), vertex(source, (4, 2, 2)))
    regions = (TopologyRegion("Fixed", (0, 0.01, 0, 1, 0, 1)), region("Line", edges=(edge,)))
    result = prepare_topology_domain(source, TopologySettings(resolution=8, volume_fraction=0.6), regions)
    assert result.is_success, result.error
    nodes = result.value.points[np.linalg.norm(result.value.force.reshape(-1, 3), axis=1) > 0]
    assert len(nodes) == 5
    assert np.allclose(nodes[:, 0], 4) and np.allclose(nodes[:, 2], 2)


def test_slanted_line_selection_does_not_select_its_bounding_rectangle():
    source = pv.PolyData(np.array(((0., 0., 0.), (1., 1., 0.), (0., 1., 0.))), faces=[3, 0, 1, 2])
    selected = selection_geometry(source, region("Line", edges=((0, 1),)))
    query = np.array(((0., 0., 0.), (0.5, 0.5, 0.), (0., 1., 0.)))
    assert selected.is_success
    assert selected_grid_mask(query, selected.value, "Line", 0.1).tolist() == [True, True, False]


def test_triangle_selection_does_not_select_its_bounding_rectangle():
    source = pv.PolyData(np.array(((0., 0., 0.), (1., 0., 0.), (0., 1., 0.))), faces=[3, 0, 1, 2])
    selected = selection_geometry(source, region("Surface", face_ids=(0,)))
    query = np.array(((0.2, 0.2, 0.), (0.9, 0.9, 0.)))
    assert selected_grid_mask(query, selected.value, "Surface", 0.1).tolist() == [True, False]


def test_surface_load_uses_only_selected_face_and_preserves_total_force(source):
    cell = np.flatnonzero(np.all(np.asarray(source.points)[source.regular_faces, 0] == 4, axis=1))[0]
    faces = tuple(TopologyPickGeometry(source).surface(int(cell)))
    regions = (TopologyRegion("Fixed", (0, 0.01, 0, 1, 0, 1)), region("Surface", face_ids=faces))
    result = prepare_topology_domain(source, TopologySettings(resolution=8, volume_fraction=0.6), regions)
    assert result.is_success, result.error
    force = result.value.force.reshape(-1, 3)
    points = result.value.points[np.linalg.norm(force, axis=1) > 0]
    assert len(points) == 25 and np.allclose(points[:, 0], 4)
    assert force.sum(axis=0) == pytest.approx((0, 0, -100))


@pytest.mark.parametrize("method,kwargs", [
    ("Point", {"point_ids": ()}), ("Point", {"point_ids": (-1,)}),
    ("Line", {"edges": ((0, 99999),)}), ("Line", {"edges": ((0, 0),)}),
    ("Surface", {"face_ids": (99999,)}), ("Unknown", {}),
])
def test_invalid_source_entities_fail_explicitly(source, method, kwargs):
    assert not selection_geometry(source, region(method, **kwargs)).is_success


def test_selected_bounds_can_be_read_as_coordinates(source):
    selected = selection_geometry(source, region("Point", point_ids=(vertex(source, (4, 2, 2)),)))
    assert selection_bounds(source, selected.value) == (1, 1, 1, 1, 1, 1)
