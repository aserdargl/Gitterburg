from __future__ import annotations

"""Export generated triangle meshes to supported mesh file formats."""

from pathlib import Path

import numpy as np

from services.export_stl import export_binary_stl
from services.mesh_export_constants import (
    MESH_EXPORT_EXTENSION_BY_FORMAT,
    MESH_EXPORT_FORMAT_3MF,
    MESH_EXPORT_FORMAT_OBJ,
    MESH_EXPORT_FORMAT_PLY,
    MESH_EXPORT_FORMAT_STL,
    MESH_EXPORT_FORMAT_VTP,
)
from services.three_mf_package import build_3mf_package


def export_model_mesh(filename, model, mesh_format):
    """Export retained disk parts without consolidating the complete mesh."""
    if not getattr(model,"mesh_chunks",()):
        return export_mesh(filename,model.vertices,model.faces,mesh_format)
    path=_path_with_extension(filename,mesh_format)
    if mesh_format==MESH_EXPORT_FORMAT_STL:
        from services.export_stl import export_model_stl

        return export_model_stl(str(path),model)
    from services.chunked_mesh_export import export_chunked_mesh

    return export_chunked_mesh(path,model,mesh_format)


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
    _export_with_pyvista(path, vertices_array, faces_array, mesh_format)


def export_mesh_path(filename: str, mesh_format: str) -> str:
    """Return filename with the expected extension for a supported format."""
    return str(_path_with_extension(filename, mesh_format))


def _path_with_extension(filename: str, mesh_format: str) -> Path:
    extension = MESH_EXPORT_EXTENSION_BY_FORMAT[mesh_format]
    path = Path(filename)
    if path.suffix.lower() == extension:
        return path
    if path.suffix.lower() in MESH_EXPORT_EXTENSION_BY_FORMAT.values():
        return path.with_suffix(extension)
    return Path(f"{path}{extension}")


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
    path.write_bytes(build_3mf_package(vertices, faces))
