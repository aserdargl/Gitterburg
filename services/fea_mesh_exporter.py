from __future__ import annotations

"""Export triangle surface and tetrahedral volume meshes to FEA formats.

Surface writers treat the generated triangle mesh as a 3-node shell surface:
Abaqus uses ``S3`` elements, Ansys uses ``SHELL181`` in a Mechanical APDL
archive (``.cdb``). Node and element IDs are 1-based as required by both
solvers.
"""

from pathlib import Path

import numpy as np

from branding import active_brand
from services.solid_volume_constants import (
    VTK_HEXAHEDRON_CELL_TYPE, VTK_QUADRATIC_HEXAHEDRON_CELL_TYPE,
    VTK_QUADRATIC_TETRA_CELL_TYPE, VTK_TETRA_CELL_TYPE,
)


_VOLUME_TYPES = {
    VTK_TETRA_CELL_TYPE: (4, "C3D4", 285),
    VTK_HEXAHEDRON_CELL_TYPE: (8, "C3D8", 185),
    VTK_QUADRATIC_TETRA_CELL_TYPE: (10, "C3D10", 187),
    VTK_QUADRATIC_HEXAHEDRON_CELL_TYPE: (20, "C3D20", 186),
}


def _generated_heading(mesh_kind: str) -> str:
    return f"{active_brand().display_name} generated {mesh_kind}"


def export_abaqus_inp(path: Path, vertices: np.ndarray, faces: np.ndarray) -> None:
    """Write an Abaqus ``.inp`` deck with S3 triangular shell elements."""
    lines = ["*HEADING", _generated_heading("mesh"), "*NODE"]
    for index, vertex in enumerate(vertices, start=1):
        x, y, z = (float(value) for value in vertex[:3])
        lines.append(f"{index}, {x:.9g}, {y:.9g}, {z:.9g}")
    lines.append("*ELEMENT, TYPE=S3, ELSET=Surface")
    for index, face in enumerate(faces, start=1):
        n1, n2, n3 = (int(value) + 1 for value in face[:3])
        lines.append(f"{index}, {n1}, {n2}, {n3}")
    _write_lines(path, lines)


def export_ansys_cdb(path: Path, vertices: np.ndarray, faces: np.ndarray) -> None:
    """Write an Ansys Mechanical APDL archive (``.cdb``) of SHELL181 elements."""
    node_count = len(vertices)
    elem_count = len(faces)
    lines = [
        "/PREP7",
        "/NOPR",
        "ET,1,181",
        f"NBLOCK,6,SOLID,{node_count},{node_count}",
        "(3i9,6e21.13e3)",
    ]
    for index, vertex in enumerate(vertices, start=1):
        x, y, z = (float(value) for value in vertex[:3])
        lines.append(f"{index:9d}{0:9d}{0:9d}{x:21.13e}{y:21.13e}{z:21.13e}")
    lines.append("N,R5.3,LOC,-1,")
    lines.append(f"EBLOCK,19,SOLID,{elem_count},{elem_count}")
    lines.append("(19i9)")
    for index, face in enumerate(faces, start=1):
        n1, n2, n3 = (int(value) + 1 for value in face[:3])
        fields = [1, 1, 1, 1, 0, 0, 0, 0, 3, 0, index, n1, n2, n3]
        lines.append("".join(f"{value:9d}" for value in fields))
    lines.append("       -1")
    lines.append("/GO")
    _write_lines(path, lines)


def export_abaqus_tet4_inp(path: Path, solid_mesh: object) -> None:
    """Write an Abaqus ``.inp`` deck with C3D4 tetrahedral solid elements."""
    points, cells = _required_typed_volume_arrays(solid_mesh, VTK_TETRA_CELL_TYPE, 4)
    lines = ["*HEADING", _generated_heading("solid mesh"), "*NODE"]
    lines.extend(_abaqus_node_lines(points))
    lines.append("*ELEMENT, TYPE=C3D4, ELSET=Solid")
    lines.extend(_abaqus_element_lines(cells))
    _write_lines(path, lines)


def export_ansys_tet4_cdb(path: Path, solid_mesh: object) -> None:
    """Write an Ansys CDB archive with SOLID285 tetrahedral elements."""
    points, cells = _required_typed_volume_arrays(solid_mesh, VTK_TETRA_CELL_TYPE, 4)
    lines = _ansys_tet_header(len(points), len(cells))
    lines.extend(_ansys_node_lines(points))
    lines.extend(_ansys_element_block(cells))
    lines.append("/GO")
    _write_lines(path, lines)


def export_abaqus_volume_inp(path: Path, solid_mesh: object) -> None:
    """Write an Abaqus ``.inp`` deck with tetrahedral or hexahedral elements."""
    points, cells, cell_type = _volume_arrays(solid_mesh)
    lines = ["*HEADING", _generated_heading("solid mesh"), "*NODE"]
    lines.extend(_abaqus_node_lines(points))
    lines.append(f"*ELEMENT, TYPE={_abaqus_volume_type(cell_type)}, ELSET=Solid")
    lines.extend(_abaqus_element_lines(cells))
    _write_lines(path, lines)


def export_ansys_volume_cdb(path: Path, solid_mesh: object) -> None:
    """Write an Ansys CDB archive with tetrahedral or hexahedral solid elements."""
    points, cells, cell_type = _volume_arrays(solid_mesh)
    lines = _ansys_volume_header(len(points), len(cells), cell_type)
    lines.extend(_ansys_node_lines(points))
    lines.extend(_ansys_element_block(cells))
    lines.append("/GO")
    _write_lines(path, lines)


def _volume_arrays(solid_mesh: object) -> tuple[np.ndarray, np.ndarray, int]:
    for cell_type, (node_count, _, _) in _VOLUME_TYPES.items():
        points, cells = _typed_volume_arrays(solid_mesh, cell_type, node_count)
        if cells.size:
            return points, cells, cell_type
    raise ValueError("No supported solid mesh data to export.")


def _typed_volume_arrays(solid_mesh: object, cell_type: int, node_count: int) -> tuple[np.ndarray, np.ndarray]:
    points = np.asarray(getattr(solid_mesh, "points"), dtype=np.float64)
    cells = _cell_connectivity(solid_mesh, cell_type, node_count)
    return points, cells if points.size else np.empty((0, node_count), dtype=np.int64)


def _required_typed_volume_arrays(solid_mesh: object, cell_type: int, node_count: int) -> tuple[np.ndarray, np.ndarray]:
    points, cells = _typed_volume_arrays(solid_mesh, cell_type, node_count)
    if points.size == 0 or cells.size == 0:
        raise ValueError("No tetrahedral solid mesh data to export.")
    return points, cells


def _cell_connectivity(solid_mesh: object, target_cell_type: int, node_count: int) -> np.ndarray:
    types = np.asarray(getattr(solid_mesh, "celltypes", ()))
    matches = types == target_cell_type
    if not np.any(matches):
        return np.empty((0, node_count), dtype=np.int64)
    connectivity = getattr(solid_mesh, "cell_connectivity", None)
    if connectivity is not None and np.all(matches):
        return np.asarray(connectivity, dtype=np.int64).reshape(-1, node_count)
    raw_cells = np.asarray(getattr(solid_mesh, "cells"), dtype=np.int64)
    cells: list[list[int]] = []
    offset = 0
    for cell_type in types:
        size = int(raw_cells[offset])
        ids = raw_cells[offset + 1: offset + 1 + size]
        if int(cell_type) == target_cell_type and size == node_count:
            cells.append([int(value) for value in ids])
        offset += size + 1
    return np.asarray(cells, dtype=np.int64)


def _abaqus_node_lines(points: np.ndarray) -> list[str]:
    return [f"{index}, {x:.9g}, {y:.9g}, {z:.9g}" for index, (x, y, z) in enumerate(points, start=1)]


def _abaqus_element_lines(cells: np.ndarray) -> list[str]:
    lines = []
    for index, cell in enumerate(cells, start=1):
        line = f"{index}, {_node_csv(cell[:15])}"
        lines.append(f"{line}," if len(cell) > 15 else line)
        if len(cell) > 15:
            lines.append(_node_csv(cell[15:]))
    return lines


def _node_csv(cell: np.ndarray) -> str:
    return ", ".join(str(int(value) + 1) for value in cell)


def _ansys_tet_header(node_count: int, elem_count: int) -> list[str]:
    return _ansys_header(node_count, elem_count, 285)


def _ansys_volume_header(node_count: int, elem_count: int, cell_type: int) -> list[str]:
    return _ansys_header(node_count, elem_count, _VOLUME_TYPES[cell_type][2])


def _ansys_header(node_count: int, elem_count: int, element_type: int) -> list[str]:
    return [
        "/PREP7",
        "/NOPR",
        f"ET,1,{element_type}",
        f"NBLOCK,6,SOLID,{node_count},{node_count}",
        "(3i9,6e21.13e3)",
    ]


def _ansys_node_lines(points: np.ndarray) -> list[str]:
    return [f"{index:9d}{0:9d}{0:9d}{x:21.13e}{y:21.13e}{z:21.13e}" for index, (x, y, z) in enumerate(points, start=1)]


def _ansys_element_block(cells: np.ndarray) -> list[str]:
    lines = ["N,R5.3,LOC,-1,", f"EBLOCK,19,SOLID,{len(cells)},{len(cells)}", "(19i9)"]
    lines.extend(_ansys_element_lines(cells))
    lines.append("       -1")
    return lines


def _ansys_element_lines(cells: np.ndarray) -> list[str]:
    lines = []
    for index, cell in enumerate(cells, start=1):
        nodes = [int(value) + 1 for value in cell]
        fields = [1, 1, 1, 1, 0, 0, 0, 0, len(nodes), 0, index, *nodes]
        for start in range(0, len(fields), 19):
            lines.append("".join(f"{value:9d}" for value in fields[start:start + 19]))
    return lines


def _abaqus_volume_type(cell_type: int) -> str:
    return _VOLUME_TYPES[cell_type][1]


def _write_lines(path: Path, lines: list[str]) -> None:
    path.write_text("\n".join(lines) + "\n", encoding="ascii")
