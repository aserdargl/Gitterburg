from __future__ import annotations

import numpy as np

_STL_TRIANGLE_DTYPE = np.dtype(
    [
        ("normal", "<f4", (3,)),
        ("v1", "<f4", (3,)),
        ("v2", "<f4", (3,)),
        ("v3", "<f4", (3,)),
        ("attr", "<u2"),
    ]
)


def export_binary_stl(
    filename: str,
    vertices: np.ndarray,
    faces: np.ndarray,
    solid_name: str = "Lattice Designer",
) -> None:
    """Write *vertices* / *faces* to *filename* as a binary STL file."""
    face_count = len(faces)
    if face_count == 0:
        raise ValueError("No mesh data to export.")

    vertices = np.asarray(vertices, dtype=np.float32)
    faces    = np.asarray(faces,    dtype=np.int32)

    v1 = vertices[faces[:, 0]]
    v2 = vertices[faces[:, 1]]
    v3 = vertices[faces[:, 2]]

    normals = np.cross(v2 - v1, v3 - v1)
    lengths = np.linalg.norm(normals, axis=1)

    valid = lengths > 1e-12
    v1, v2, v3 = v1[valid], v2[valid], v3[valid]
    normals = normals[valid] / lengths[valid, np.newaxis]

    face_count = int(valid.sum())
    if face_count == 0:
        raise ValueError("No valid (non-degenerate) faces to export.")

    header = bytearray(80)
    encoded = solid_name.encode("ascii", errors="ignore")[:80]
    header[: len(encoded)] = encoded

    with open(filename, "wb") as fh:
        fh.write(header)
        fh.write(np.uint32(face_count).tobytes())
        triangles = np.empty(face_count, dtype=_STL_TRIANGLE_DTYPE)
        triangles["normal"] = normals.astype(np.float32, copy=False)
        triangles["v1"] = v1.astype(np.float32, copy=False)
        triangles["v2"] = v2.astype(np.float32, copy=False)
        triangles["v3"] = v3.astype(np.float32, copy=False)
        triangles["attr"].fill(0)
        fh.write(triangles.tobytes())
