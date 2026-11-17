from __future__ import annotations

from pathlib import Path

import numpy as np

from branding import active_brand
from services.binary_stl_stream_writer import BinaryStlStreamWriter
from services.model_mesh_parts import iter_model_mesh_parts


def export_binary_stl(
    filename: str,
    vertices: np.ndarray,
    faces: np.ndarray,
    solid_name: str | None = None,
) -> None:
    """Write *vertices* / *faces* to *filename* as a binary STL file."""
    if len(faces) == 0:
        raise ValueError("No mesh data to export.")
    writer = BinaryStlStreamWriter(
        Path(filename),
        solid_name or active_brand().display_name,
    )
    writer.append(vertices, faces)
    if writer.face_count == 0:
        writer.abort()
        raise ValueError("No valid (non-degenerate) faces to export.")
    writer.finish()


def export_model_stl(filename: str, model, cancel_check=None) -> None:
    """Export exact stored blocks without materializing the complete mesh."""
    writer = BinaryStlStreamWriter(Path(filename), active_brand().display_name)
    try:
        from services.model_service_fields import _raise_if_cancelled

        for chunk in iter_model_mesh_parts(model):
            _raise_if_cancelled(cancel_check)
            writer.append(chunk.vertices, chunk.faces)
        _raise_if_cancelled(cancel_check)
        if writer.face_count == 0:
            raise ValueError("No valid faces to export.")
        writer.finish()
    except BaseException:
        writer.abort()
        raise
