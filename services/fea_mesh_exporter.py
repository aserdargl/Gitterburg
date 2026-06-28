from __future__ import annotations

"""Export triangle surface meshes to Ansys and Abaqus FEA formats.

Both writers treat the generated triangle mesh as a 3-node shell surface:
Abaqus uses ``S3`` elements, Ansys uses ``SHELL181`` in a Mechanical APDL
archive (``.cdb``). Node and element IDs are 1-based as required by both
solvers.
"""

from pathlib import Path

import numpy as np


def export_abaqus_inp(path: Path, vertices: np.ndarray, faces: np.ndarray) -> None:
    """Write an Abaqus ``.inp`` deck with S3 triangular shell elements."""
    lines = ["*HEADING", "Gitterburg generated mesh", "*NODE"]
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


def _write_lines(path: Path, lines: list[str]) -> None:
    path.write_text("\n".join(lines) + "\n", encoding="ascii")
