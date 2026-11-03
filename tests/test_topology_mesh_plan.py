"""Mesh controls honor manual sizing and bound allocations before voxelization."""
from dataclasses import replace

import numpy as np
import pyvista as pv
import pytest

from services.topology_domain import prepare_topology_mesh
from services.topology_mesh_plan import plan_topology_mesh
from services.topology_models import TopologySettings, MESH_ELEMENT_SIZE, MESH_AXIS_RESOLUTION

BOUNDS = (0, 2, 0, 20, 0, 10)


@pytest.mark.parametrize("mode,size,resolution,shape,spacing", [
    (MESH_ELEMENT_SIZE, 0.5, 16, (4, 40, 20), 0.5),
    (MESH_AXIS_RESOLUTION, 1, 40, (4, 40, 20), 0.5),
])
def test_manual_sizing_is_used_by_actual_mesh(mode, size, resolution, shape, spacing):
    settings = TopologySettings(mesh_mode=mode, element_size=size, resolution=resolution)
    source = pv.Box(bounds=BOUNDS).triangulate()
    original = source.points.copy()
    result = prepare_topology_mesh(source, settings)
    assert result.is_success, result.error
    domain = result.value
    assert domain.grid_shape == shape
    assert domain.spacing == spacing
    assert domain.mesh.n_cells == np.prod(shape)
    assert domain.fixed.size == 0 and not np.any(domain.force)
    assert np.array_equal(source.points, original)


@pytest.mark.parametrize("settings", [
    TopologySettings(mesh_mode=MESH_ELEMENT_SIZE, element_size=2),
    TopologySettings(mesh_mode=MESH_AXIS_RESOLUTION, resolution=16),
])
def test_manual_coarse_mesh_is_rejected_without_silent_refinement(settings):
    result = plan_topology_mesh(BOUNDS, settings)
    assert not result.is_success
    assert "too coarse" in result.error
    assert "<= 1 mm" in result.error and ">= 20" in result.error


def test_budget_rejection_precedes_surface_sampling(monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("Unsafe mesh reached surface sampling")
    monkeypatch.setattr(pv.PolyData, "select_interior_points", fail)
    settings = TopologySettings(mesh_mode=MESH_ELEMENT_SIZE, element_size=0.1)
    result = prepare_topology_mesh(pv.Box(bounds=BOUNDS), settings)
    assert not result.is_success and "budget" in result.error


@pytest.mark.parametrize("size", [0, -1, float("nan"), float("inf"), 1e-320])
def test_invalid_or_extreme_sizes_return_errors(size):
    result = plan_topology_mesh(BOUNDS, TopologySettings(mesh_mode=MESH_ELEMENT_SIZE, element_size=size))
    assert not result.is_success


def test_thickness_setting_refines_only_automatic_mode():
    automatic = TopologySettings(min_thickness_cells=4)
    result = plan_topology_mesh(BOUNDS, automatic)
    assert result.is_success and result.value.shape == (4, 40, 20)
    assert result.value.adjusted
    manual = plan_topology_mesh(BOUNDS, replace(automatic, mesh_mode=MESH_AXIS_RESOLUTION))
    assert not manual.is_success and ">= 40" in manual.error
