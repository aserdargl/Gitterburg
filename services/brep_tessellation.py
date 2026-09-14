from __future__ import annotations

"""Tessellate Open CASCADE BREP shapes into triangle arrays.

STEP and IGES both store boundary-representation geometry (curved surfaces,
not triangles). The OCP kernel loads them into a shared shape type, so the
meshing and triangle-extraction logic is identical for both formats and lives
here.
"""

import numpy as np
from OCP.BRep import BRep_Tool
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS

# Tessellation tolerances for BREP import. Linear deflection bounds the chord
# error between the curved surface and its triangle approximation (mm); angular
# deflection bounds the normal deviation (radians). Tight enough for lattice
# masking without producing an excessive triangle count.
BREP_IMPORT_LINEAR_DEFLECTION_MM = 0.1
BREP_IMPORT_ANGULAR_DEFLECTION_RAD = 0.5


def tessellate_shape(
    shape,
    linear_deflection: float = BREP_IMPORT_LINEAR_DEFLECTION_MM,
    angular_deflection: float = BREP_IMPORT_ANGULAR_DEFLECTION_RAD,
) -> tuple[np.ndarray, np.ndarray]:
    """Return (vertices, triangle faces) meshed from a BREP shape."""
    vertices, faces, _identifiers = tessellate_shape_with_face_ids(
        shape, linear_deflection, angular_deflection,
    )
    return vertices, faces


def tessellate_shape_with_face_ids(
    shape,
    linear_deflection: float = BREP_IMPORT_LINEAR_DEFLECTION_MM,
    angular_deflection: float = BREP_IMPORT_ANGULAR_DEFLECTION_RAD,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return indexed triangles and their one-based source BRep face IDs."""
    BRepMesh_IncrementalMesh(shape, linear_deflection, False, angular_deflection, True)
    vertex_blocks: list[np.ndarray] = []
    face_blocks: list[np.ndarray] = []
    identifier_blocks: list[np.ndarray] = []
    explorer = TopExp_Explorer(shape, TopAbs_FACE)
    face_identifier = 1
    while explorer.More():
        count = len(face_blocks)
        _append_face_blocks(explorer.Current(), vertex_blocks, face_blocks)
        if len(face_blocks) > count:
            identifier_blocks.append(np.full(len(face_blocks[-1]), face_identifier, dtype=np.int32))
        face_identifier += 1
        explorer.Next()
    if not vertex_blocks or not face_blocks:
        raise ValueError("BREP shape did not tessellate into any triangles.")
    return np.vstack(vertex_blocks), np.vstack(face_blocks), np.concatenate(identifier_blocks)


def _append_face_blocks(
    face_shape,
    vertex_blocks: list[np.ndarray],
    face_blocks: list[np.ndarray],
) -> None:
    face = TopoDS.Face_s(face_shape)
    location = TopLoc_Location()
    triangulation = BRep_Tool.Triangulation_s(face, location)
    if triangulation is None:
        return
    vertices = _face_vertices(triangulation, location)
    faces = _face_triangles(triangulation, face.Orientation() == TopAbs_REVERSED)
    if not len(vertices) or not len(faces):
        return
    face_blocks.append(faces + sum(len(block) for block in vertex_blocks))
    vertex_blocks.append(vertices)


def _face_vertices(triangulation, location: TopLoc_Location) -> np.ndarray:
    transform = location.Transformation()
    rows = []
    for index in range(1, triangulation.NbNodes() + 1):
        point = triangulation.Node(index).Transformed(transform)
        rows.append([point.X(), point.Y(), point.Z()])
    return np.asarray(rows, dtype=np.float32)


def _face_triangles(triangulation, reversed_face: bool) -> np.ndarray:
    rows = []
    for index in range(1, triangulation.NbTriangles() + 1):
        triangle = triangulation.Triangle(index)
        a, b, c = triangle.Value(1) - 1, triangle.Value(2) - 1, triangle.Value(3) - 1
        rows.append([a, c, b] if reversed_face else [a, b, c])
    return np.asarray(rows, dtype=np.int32)
