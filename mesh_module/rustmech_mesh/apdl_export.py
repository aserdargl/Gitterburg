"""Write RustMech solid meshes as ANSYS APDL commands."""

from pathlib import Path

import numpy as np
import pyvista as pv

from .model import FEMesh
from .rust_mesh import write_apdl


_SOLID_ELEMENTS = {
    pv.CellType.HEXAHEDRON: (185, 8),
    pv.CellType.QUADRATIC_HEXAHEDRON: (186, 20),
    pv.CellType.TETRA: (285, 4),
    pv.CellType.QUADRATIC_TETRA: (187, 10),
}


def write_apdl_mesh(mesh: FEMesh, path: Path) -> None:
    grid = mesh.grid
    element_type, connectivity = _solid_connectivity(grid)
    write_apdl(
        path, grid.points, grid.point_data["ansys_node_num"], connectivity,
        grid.cell_data["ansys_elem_num"], element_type,
    )


def _solid_connectivity(grid):
    if grid.n_cells:
        cell_types = grid.celltypes
        element = _SOLID_ELEMENTS.get(cell_types[0])
        if element is not None and np.all(cell_types == cell_types[0]):
            element_type, width = element
            return element_type, grid.cell_connectivity.reshape(-1, width)
    raise ValueError("Expected a homogeneous HEX8, HEX20, TET4 or TET10 solid mesh.")
