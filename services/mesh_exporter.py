from __future__ import annotations

"""Export generated triangle meshes to supported mesh file formats."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

from services.cfd_surface_mesh_exporter import export_fluent_surface_mesh
from services.export_stl import export_binary_stl
from services.fea_mesh_exporter import export_abaqus_inp, export_ansys_cdb
from services.mesh_export_constants import (
    MESH_EXPORT_EXTENSION_BY_FORMAT,
    MESH_EXPORT_FORMAT_3MF,
    MESH_EXPORT_FORMAT_ABAQUS,
    MESH_EXPORT_FORMAT_ANSYS,
    MESH_EXPORT_FORMAT_FLUENT,
    MESH_EXPORT_FORMAT_OBJ,
    MESH_EXPORT_FORMAT_PLY,
    MESH_EXPORT_FORMAT_STL,
    MESH_EXPORT_FORMAT_STEP,
    MESH_EXPORT_FORMAT_VTP,
)

_THREED_MODEL_PATH = "3D/3dmodel.model"
_CONTENT_TYPES_PATH = "[Content_Types].xml"
_RELATIONSHIP_PATH = "_rels/.rels"
_MODEL_CONTENT_TYPE = "application/vnd.ms-package.3dmanufacturing-3dmodel+xml"
_MODEL_RELATIONSHIP_TYPE = "http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"
_THREED_NAMESPACE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
_RELATIONSHIP_NAMESPACE = "http://schemas.openxmlformats.org/package/2006/relationships"


def export_mesh(filename: str, vertices: np.ndarray, faces: np.ndarray, mesh_format: str) -> None:
    """Write triangle mesh data to one supported export format."""
    path = _path_with_extension(filename, mesh_format)
    vertices_array, faces_array = _mesh_arrays(vertices, faces)
    if mesh_format == MESH_EXPORT_FORMAT_STL:
        export_binary_stl(str(path), vertices_array, faces_array)
        return
    if mesh_format == MESH_EXPORT_FORMAT_3MF:
        _export_3mf(path, vertices_array, faces_array)
        return
    if mesh_format == MESH_EXPORT_FORMAT_ABAQUS:
        export_abaqus_inp(path, vertices_array, faces_array)
        return
    if mesh_format == MESH_EXPORT_FORMAT_ANSYS:
        export_ansys_cdb(path, vertices_array, faces_array)
        return
    if mesh_format == MESH_EXPORT_FORMAT_FLUENT:
        export_fluent_surface_mesh(path, vertices_array, faces_array)
        return
    if mesh_format == MESH_EXPORT_FORMAT_STEP:
        from services.step_mesh_exporter import export_step_mesh

        export_step_mesh(path, vertices_array, faces_array)
        return
    _export_with_pyvista(path, vertices_array, faces_array, mesh_format)


def export_mesh_path(filename: str, mesh_format: str) -> str:
    """Return filename with the expected extension for a supported format."""
    return str(_path_with_extension(filename, mesh_format))


def _path_with_extension(filename: str, mesh_format: str) -> Path:
    extension = MESH_EXPORT_EXTENSION_BY_FORMAT[mesh_format]
    path = Path(filename)
    if mesh_format == MESH_EXPORT_FORMAT_STEP and path.suffix.lower() == ".stp":
        return path
    return path if path.suffix.lower() == extension else path.with_suffix(extension)


def _mesh_arrays(vertices: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    vertices_array = np.asarray(vertices, dtype=np.float32)
    faces_array = np.asarray(faces, dtype=np.int32)
    if len(faces_array) == 0:
        raise ValueError("No mesh data to export.")
    return vertices_array, faces_array


def _export_with_pyvista(path: Path, vertices: np.ndarray, faces: np.ndarray, mesh_format: str) -> None:
    if mesh_format not in {MESH_EXPORT_FORMAT_OBJ, MESH_EXPORT_FORMAT_PLY, MESH_EXPORT_FORMAT_VTP}:
        raise ValueError(f"Unsupported mesh export format: {mesh_format}")
    import pyvista as pv

    mesh = pv.PolyData(vertices, _pyvista_faces(faces))
    mesh.save(str(path))


def _pyvista_faces(faces: np.ndarray) -> np.ndarray:
    sizes = np.full((len(faces), 1), 3, dtype=np.int32)
    return np.hstack((sizes, faces)).ravel()


def _export_3mf(path: Path, vertices: np.ndarray, faces: np.ndarray) -> None:
    with ZipFile(path, "w", ZIP_DEFLATED) as package:
        package.writestr(_CONTENT_TYPES_PATH, _content_types_xml())
        package.writestr(_RELATIONSHIP_PATH, _relationships_xml())
        package.writestr(_THREED_MODEL_PATH, _model_xml(vertices, faces))


def _content_types_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        f'<Override PartName="/{_THREED_MODEL_PATH}" ContentType="{_MODEL_CONTENT_TYPE}"/>'
        "</Types>"
    )


def _relationships_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<Relationships xmlns="{_RELATIONSHIP_NAMESPACE}">'
        f'<Relationship Target="/{_THREED_MODEL_PATH}" Id="rel0" Type="{_MODEL_RELATIONSHIP_TYPE}"/>'
        "</Relationships>"
    )


def _model_xml(vertices: np.ndarray, faces: np.ndarray) -> str:
    vertex_xml = "".join(_vertex_xml(vertex) for vertex in vertices)
    triangle_xml = "".join(_triangle_xml(face) for face in faces)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<model unit="millimeter" xml:lang="en-US" xmlns="{_THREED_NAMESPACE}">'
        "<resources><object id=\"1\" type=\"model\"><mesh>"
        f"<vertices>{vertex_xml}</vertices><triangles>{triangle_xml}</triangles>"
        "</mesh></object></resources><build><item objectid=\"1\"/></build></model>"
    )


def _vertex_xml(vertex: np.ndarray) -> str:
    x, y, z = (float(value) for value in vertex[:3])
    return f'<vertex x="{x:.9g}" y="{y:.9g}" z="{z:.9g}"/>'


def _triangle_xml(face: np.ndarray) -> str:
    v1, v2, v3 = (int(value) for value in face[:3])
    return f'<triangle v1="{v1}" v2="{v2}" v3="{v3}"/>'

