from dataclasses import replace

import meshio
import numpy as np
import pyvista as pv
import pytest

from mesh_module.rustmech_mesh import MeshSettings
from services.fea_mesh_exporter import export_abaqus_volume_inp, export_ansys_volume_cdb
from services.rustmech_meshing import generate_workbench_mesh


@pytest.mark.parametrize(("element", "vtk_type", "abaqus", "ansys", "width"), [
    ("TET4", pv.CellType.TETRA, "tetra", 285, 4),
    ("TET10", pv.CellType.QUADRATIC_TETRA, "tetra10", 187, 10),
    ("HEX8", pv.CellType.HEXAHEDRON, "hexahedron", 185, 8),
    ("HEX20", pv.CellType.QUADRATIC_HEXAHEDRON, "hexahedron20", 186, 20),
])
def test_translated_surface_mesh_and_exports(tmp_path, element, vtk_type, abaqus, ansys, width):
    surface = pv.Box(bounds=(-4, -2, 1, 2, 10, 11)).triangulate()
    path = tmp_path / "part.vtp"
    surface.save(path)
    settings = MeshSettings(mesh_type=element, mesh_resolution=0.5, local_mesh_size=0.25)
    result = generate_workbench_mesh(settings, path=str(path), chunked=True)
    grid = result.grid
    assert np.all(grid.celltypes == vtk_type)
    np.testing.assert_allclose(grid.bounds, surface.bounds)
    expected_connectivity = grid.cell_connectivity.reshape(-1, width)

    saved = tmp_path / "mesh.vtu"
    grid.save(saved)
    np.testing.assert_array_equal(pv.read(saved).cell_connectivity, grid.cell_connectivity)

    inp = tmp_path / "mesh.inp"
    export_abaqus_volume_inp(inp, grid)
    np.testing.assert_array_equal(meshio.read(inp).cells_dict[abaqus], expected_connectivity)

    cdb = tmp_path / "mesh.cdb"
    export_ansys_volume_cdb(cdb, grid)
    text = cdb.read_text()
    assert f"ET,1,{ansys}\n" in text
    rows = text.split("(19i9)\n", 1)[1].split("       -1\n", 1)[0].splitlines()
    numeric = [int(row[start:start + 9]) for row in rows for start in range(0, len(row), 9)]
    records = np.asarray(numeric).reshape(-1, 11 + width)
    np.testing.assert_array_equal(records[:, 11:] - 1, expected_connectivity)


def test_current_surface_rejects_open_geometry_and_periodic_strategy():
    surface = pv.Box().triangulate()
    settings = MeshSettings(mesh_type="TET4", mesh_resolution=0.5, local_mesh_size=0.25)
    with pytest.raises(ValueError, match="repeating specimen"):
        generate_workbench_mesh(replace(settings, tetra_strategy="periodic"), surface=surface)
    with pytest.raises(ValueError, match="closed, manifold"):
        generate_workbench_mesh(settings, surface=pv.Plane().triangulate())


def test_periodic_specimen_uses_rustmech_route():
    settings = MeshSettings(
        size=2, cell_size=1, structure_family="lattice", structure_name="BCC", mesh_type="TET4",
        mesh_resolution=0.2, local_mesh_size=0.125, tetra_strategy="periodic",
    )
    result = generate_workbench_mesh(settings, chunked=True)
    assert result.method == "Periodic LATTICE cells"
    assert result.grid.n_cells
