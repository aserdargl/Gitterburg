from __future__ import annotations

"""Build standards-compliant 3MF mesh packages."""

from contextlib import contextmanager
from io import BytesIO
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

from services.native_indexed_mesh import create_encoder, mesh_batches, write_indexed_mesh
from services.three_mf_package_constants import (
    CONTENT_TYPES_PATH,
    MODEL_CONTENT_TYPE,
    RELATIONSHIP_CONTENT_TYPE,
    MODEL_RELATIONSHIP_TYPE,
    RELATIONSHIP_NAMESPACE,
    RELATIONSHIP_PATH,
    THREE_MF_MODEL_PATH,
    THREE_MF_NAMESPACE,
)


def build_3mf_package(
    vertices: np.ndarray, faces: np.ndarray, object_name: str = "Gitterburg Model",
) -> bytes:
    """Return one 3MF package containing the supplied triangle mesh."""
    output = BytesIO()
    with open_3mf_package(output) as package:
        package.writestr(THREE_MF_MODEL_PATH, _model_payload(vertices, faces, object_name))
    return output.getvalue()


@contextmanager
def open_3mf_package(destination):
    """Open a package for writing its model part."""
    with ZipFile(destination, "w", ZIP_DEFLATED, allowZip64=True) as package:
        package.writestr(CONTENT_TYPES_PATH, _content_types_xml())
        package.writestr(RELATIONSHIP_PATH, _relationships_xml())
        yield package


def _model_payload(vertices: np.ndarray, faces: np.ndarray, object_name: str) -> bytes | str:
    if (isinstance(vertices, np.ndarray) and vertices.ndim == 2 and vertices.shape[1] >= 3
            and vertices.dtype.kind in "fiu"
            and isinstance(faces, np.ndarray) and faces.ndim == 2 and faces.shape[1] >= 3
            and (faces.dtype.kind == "i" or (faces.dtype.kind == "u" and faces.dtype.itemsize < 8))
            and isinstance(object_name, str)):
        encoder = create_encoder("3MF", len(vertices), len(faces), object_name)
        if encoder is not None:
            model = BytesIO()
            write_indexed_mesh(model, encoder, mesh_batches(vertices), mesh_batches(faces), len(faces))
            return model.getvalue()
    return _model_xml(vertices, faces, object_name)


def _content_types_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        f'<Default Extension="rels" ContentType="{RELATIONSHIP_CONTENT_TYPE}"/>'
        f'<Override PartName="/{THREE_MF_MODEL_PATH}" ContentType="{MODEL_CONTENT_TYPE}"/>'
        "</Types>"
    )


def _relationships_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<Relationships xmlns="{RELATIONSHIP_NAMESPACE}">'
        f'<Relationship Target="/{THREE_MF_MODEL_PATH}" Id="rel0" Type="{MODEL_RELATIONSHIP_TYPE}"/>'
        "</Relationships>"
    )


def _model_xml(vertices: np.ndarray, faces: np.ndarray, object_name: str) -> str:
    vertex_xml = "".join(_vertex_xml(vertex) for vertex in vertices)
    triangle_xml = "".join(_triangle_xml(face) for face in faces)
    safe_name = escape(object_name, {'"': "&quot;"})
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<model unit="millimeter" xml:lang="en-US" xmlns="{THREE_MF_NAMESPACE}">'
        f'<metadata name="Title">{safe_name}</metadata>'
        '<metadata name="Application">Gitterburg</metadata>'
        f'<resources><object id="1" type="model" name="{safe_name}"><mesh>'
        f"<vertices>{vertex_xml}</vertices><triangles>{triangle_xml}</triangles>"
        '</mesh></object></resources><build><item objectid="1"/></build></model>'
    )


def _vertex_xml(vertex: np.ndarray) -> str:
    x, y, z = (float(value) for value in vertex[:3])
    return f'<vertex x="{x:.9g}" y="{y:.9g}" z="{z:.9g}"/>'


def _triangle_xml(face: np.ndarray) -> str:
    v1, v2, v3 = (int(value) for value in face[:3])
    return f'<triangle v1="{v1}" v2="{v2}" v3="{v3}"/>'
