"""Real solid geometry coating with one shared preview/export result."""

import numpy as np
import pyvista as pv
import trimesh

from services.result import Result
from services.texture.coating_constants import BASIC_COATING_SHAPES as BASIC_COATING_SHAPES
from services.texture.coating_constants import COATING_SHAPES, MAX_COATING_TRIANGLES
from services.texture.coating_placement import coating_frames
from services.texture.face_selection import selected_surface_mesh


def apply_geometry_coating(mesh, selected_faces, shape="Sphere", size_mm=2.0,
                           height_mm=2.0, gap_mm=1.0, embed_mm=0.3,
                           rotation_degrees=0.0, stl_path="", length_mm=None,
                           protrusion_mm=None) -> Result:
    """Place rigid solids on selected surfaces and union them into a closed base."""
    length_mm = size_mm if length_mm is None else length_mm
    if protrusion_mm is not None:
        height_mm = protrusion_mm + embed_mm
        if not np.isfinite(protrusion_mm) or protrusion_mm <= 0:
            return Result.fail("Height above the surface must be positive.")
        if shape in {"Sphere", "Cube"} and not np.isclose(size_mm, height_mm):
            return Result.fail("Sphere diameter or cube side must equal exposed height plus embed depth.")
    values = (size_mm, length_mm, height_mm, gap_mm, embed_mm, rotation_degrees)
    if not np.isfinite(values).all() or min(size_mm, length_mm, height_mm) <= 0 or gap_mm < 0:
        return Result.fail("Size and height must be positive; gap must be nonnegative.")
    if not 0 < embed_mm < height_mm:
        return Result.fail("Embed must be greater than zero and less than element height.")
    if shape not in COATING_SHAPES:
        return Result.fail("Choose a supported coating shape.")
    try:
        base = _as_trimesh(mesh)
        if not base.is_volume:
            return Result.fail("3D coating requires a closed, consistently oriented base solid.")
        template = _template(shape, stl_path)
        if not template.is_volume:
            return Result.fail("The coating STL must be a closed solid.")
        rectangular = shape == "Rectangular Prism"
        template = _resize(template, size_mm, height_mm, embed_mm, length_mm if rectangular else None)
        pitch = (size_mm + gap_mm, length_mm + gap_mm) if rectangular else size_mm + gap_mm
        placement = coating_frames(selected_surface_mesh(mesh, selected_faces), pitch, rotation_degrees)
        if not placement.is_success:
            return placement
        if len(template.faces) * len(placement.value) + len(base.faces) > MAX_COATING_TRIANGLES:
            return Result.fail("Coating exceeds the triangle limit. Simplify the STL or increase the gap.")
        parts = [_placed(template, frame) for frame in placement.value]
        combined = trimesh.boolean.union([base, *parts], engine="manifold")
        if combined is None or not combined.is_volume:
            return Result.fail("Coating could not produce a closed solid.")
        faces = np.column_stack((np.full(len(combined.faces), 3), combined.faces))
        return Result.ok(pv.PolyData(combined.vertices, faces.ravel()))
    except (ValueError, RuntimeError, OSError, ImportError) as error:
        return Result.fail(str(error))


def _as_trimesh(mesh):
    surface = mesh.triangulate().clean()
    return trimesh.Trimesh(np.asarray(surface.points), np.asarray(surface.faces).reshape(-1, 4)[:, 1:])


def _template(shape, path):
    if shape == "STL":
        return trimesh.load(path, force="mesh")
    if shape == "Sphere":
        return trimesh.creation.icosphere(subdivisions=2)
    if shape in {"Cube", "Rectangular Prism"}:
        return trimesh.creation.box()
    if shape == "Cylinder":
        return trimesh.creation.cylinder(radius=0.5, height=1.0, sections=24)
    if shape == "Cone":
        return trimesh.creation.cone(radius=0.5, height=1.0, sections=24)
    return trimesh.creation.cone(radius=0.5, height=1.0, sections=4)


def _resize(template, size, height, embed, length=None):
    template = template.copy()
    spans = np.ptp(template.vertices, axis=0)
    if np.any(spans <= 0):
        raise ValueError("Coating geometry must have three nonzero dimensions.")
    center = (template.bounds[0] + template.bounds[1]) / 2
    template.vertices -= np.array((center[0], center[1], template.bounds[0, 2]))
    horizontal = (size / spans[0], length / spans[1]) if length is not None else (size / max(spans[:2]),) * 2
    template.vertices *= np.array((*horizontal, height / spans[2]))
    template.vertices[:, 2] -= embed
    return template


def _placed(template, frame):
    anchor, u, v, normal = frame
    instance = template.copy()
    instance.vertices = template.vertices @ np.stack((u, v, normal)) + anchor
    return instance
