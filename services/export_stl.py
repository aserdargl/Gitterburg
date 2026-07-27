from __future__ import annotations

from pathlib import Path

import numpy as np

from services.binary_stl_stream_writer import BinaryStlStreamWriter


def export_binary_stl(
    filename: str,
    vertices: np.ndarray,
    faces: np.ndarray,
    solid_name: str = "Gitterburg",
) -> None:
    """Write *vertices* / *faces* to *filename* as a binary STL file."""
    if len(faces) == 0:
        raise ValueError("No mesh data to export.")
    writer = BinaryStlStreamWriter(Path(filename), solid_name)
    writer.append(vertices, faces)
    if writer.face_count == 0:
        writer.abort()
        raise ValueError("No valid (non-degenerate) faces to export.")
    writer.finish()
