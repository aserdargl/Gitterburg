from dataclasses import replace
from threading import Event

import numpy as np
import pyvista as pv
import pytest

from rustmech_mesh import (
    FlowSettings,
    MeshSettings,
    PreviewWorker,
    build_flow_grid,
    build_trimmed_tet4,
    generate_volume_mesh,
    make_surface,
    mesh_quality,
    write_poly_mesh,
)
from rustmech_mesh.model import TET_EDGES


@pytest.mark.parametrize(
    ("element_type", "cell_type", "nodes_per_cell"),
    [("HEX8", pv.CellType.HEXAHEDRON, 8), ("HEX20", pv.CellType.QUADRATIC_HEXAHEDRON, 20)],
)
def test_generated_hex_grid(element_type, cell_type, nodes_per_cell):
    settings = MeshSettings(size=1, cell_size=1, mesh_type=element_type, mesh_resolution=0.1)
    mesh = generate_volume_mesh(settings)

    assert mesh.grid.n_cells > 0
    assert np.all(mesh.grid.celltypes == cell_type)
    assert mesh.grid.cell_connectivity.size == mesh.grid.n_cells * nodes_per_cell
    assert mesh.solve_errors == []
    assert mesh.candidate_elements == mesh.grid.n_cells + mesh.removed_grid.n_cells


def test_imported_tetrahedra_preserve_volume_and_share_midside_nodes(tmp_path):
    path = tmp_path / "cube.vtp"
    pv.Box(bounds=(0, 1, 0, 1, 0, 1)).triangulate().save(path)
    settings = MeshSettings(
        size=1, cell_size=0.5, mesh_type="TET4", mesh_resolution=0.5,
        local_mesh_size=0.3, imported_geometry_path=str(path),
    )
    surface = make_surface(settings)
    linear = generate_volume_mesh(settings, surface)
    quadratic = generate_volume_mesh(replace(settings, mesh_type="TET10"), surface)

    corners = linear.grid.cell_connectivity.reshape(-1, 4)
    elevated = quadratic.grid.cell_connectivity.reshape(-1, 10)
    assert linear.grid.field_data["meshing_method"][0] == "Netgen"
    assert np.all(quadratic.grid.celltypes == pv.CellType.QUADRATIC_TETRA)
    np.testing.assert_array_equal(quadratic.grid.points[elevated[:, :4]], linear.grid.points[corners])
    for index, (a, b) in enumerate(TET_EDGES, start=4):
        np.testing.assert_allclose(
            quadratic.grid.points[elevated[:, index]],
            (linear.grid.points[corners[:, a]] + linear.grid.points[corners[:, b]]) / 2,
        )
    assert quadratic.solve_errors == []
    assert quadratic.fraction == pytest.approx(100)
    assert mesh_quality(quadratic.grid)[1]["invalid_or_unmeasurable"] == 0


def test_periodic_mesh_and_trimming():
    settings = MeshSettings(
        size=2, cell_size=1, structure_family="lattice", structure_name="BCC",
        mesh_type="TET4", mesh_resolution=0.2, local_mesh_size=0.125, tetra_strategy="periodic",
    )
    volume = generate_volume_mesh(settings, make_surface(settings, chunked=True))
    assert volume.grid.field_data["meshing_method"][0] == "Periodic LATTICE cells"
    assert volume.solve_errors == []
    assert mesh_quality(volume.grid)[1]["invalid_or_unmeasurable"] == 0

    trimmed = build_trimmed_tet4(lambda points: points[:, 2] - 0.5, 8)
    assert trimmed.volume == pytest.approx(0.5)


def test_preview_process_reuses_surface_and_mesh():
    settings = MeshSettings(size=1, cell_size=1, mesh_resolution=0.1)
    worker = PreviewWorker()
    try:
        initial = worker.build(settings, None, None, Event())
        assert initial.mesh is None
        result = worker.build(settings, initial, None, Event(), include_mesh=True)
        assert result.surface is initial.surface
        assert result.mesh.grid.n_cells > 0
        reused = worker.build(settings, result, None, Event(), include_mesh=True)
        assert reused.mesh is result.mesh
    finally:
        worker.close()


def test_cartesian_fluid_mesh_exports_in_metres(tmp_path):
    settings = MeshSettings(size=2, cell_size=1)
    flow = FlowSettings(
        empty_pipe=True, cells_across=8, channel_shape="rectangular", width_mm=2,
        height_mm=2, inlet_length_mm=1, outlet_length_mm=1,
    )
    grid, report = build_flow_grid(settings, flow)
    assert grid.n_cells == report["fluid_cells"] == 1024
    np.testing.assert_allclose(grid.bounds, (0, 0.002, 0, 0.002, -0.001, 0.003))
    write_poly_mesh(grid, tmp_path)
    assert set(path.name for path in tmp_path.iterdir()) == {
        "points", "faces", "owner", "neighbour", "boundary",
    }
