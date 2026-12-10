"""Bridge desktop surface meshes to the native planar section kernel."""

import logging

import numpy as np

from core.rust_backend import RustGridBackend

_RUST = RustGridBackend()
_LOG = logging.getLogger(__name__)


def native_surface_section(meshes, normal, origin):
    """Return (cap, complete), or None when the native path is unavailable."""
    direction = np.asarray(normal, dtype=float)
    axis = int(np.argmax(np.abs(direction)))
    if direction[axis] <= 0 or np.count_nonzero(direction) != 1:
        return None
    build = _RUST.section_cap_builder()
    if build is None:
        return None

    import pyvista as pv

    inputs = []
    for mesh in meshes:
        if not isinstance(mesh, pv.PolyData) or not mesh.is_all_triangles:
            return None
        inputs.append((
            np.ascontiguousarray(mesh.points, dtype=np.float64),
            np.ascontiguousarray(mesh.regular_faces, dtype=np.int64),
        ))
    try:
        points, faces, complete = build(inputs, axis, float(origin[axis]))
    except ValueError:
        _LOG.debug("Native surface section could not be constructed", exc_info=True)
        return None
    if not len(faces):
        return None, complete
    return pv.PolyData.from_regular_faces(points, faces, deep=True), complete
