"""Reversible build-plate supports for triangle meshes, including disk chunks."""

from dataclasses import asdict, dataclass, replace
from math import pi

import numpy as np

from services.mesh_chunk import MeshChunk
from services.model_mesh_parts import iter_model_mesh_parts

SUPPORTS_KEY = "conical_supports"
MAX_SUPPORT_SITES = 4096


@dataclass(frozen=True)
class SupportSettings:
    height: float = 5.0
    base_diameter: float = 2.0
    tip_diameter: float = 0.5
    spacing: float = 5.0
    embed: float = 0.2

    def validate(self):
        values = tuple(asdict(self).values())
        if not np.isfinite(values).all() or min(values) <= 0:
            raise ValueError("Support dimensions must be finite and greater than zero.")
        if self.tip_diameter > self.base_diameter:
            raise ValueError("Tip diameter cannot exceed base diameter.")
        if self.spacing <= self.base_diameter:
            raise ValueError("Support spacing must exceed base diameter.")


def support_source(model):
    return getattr(model, "_conical_support_source", model)


def add_conical_supports(model, settings, cancel_check=None):
    """Ray-test from below; keep specimen geometry and statistics unchanged.

    Closed frustums overlap the specimen by embed mm. They are separate mesh
    shells in STL/3MF, interpreted together as print geometry by the slicer.
    Never consolidate disk meshes or enable Chunked Mode implicitly.
    """
    source = support_source(model)
    if not settings:
        return source
    settings = SupportSettings(**settings) if isinstance(settings, dict) else settings
    settings.validate()
    if model.profile.get(SUPPORTS_KEY) == asdict(settings):
        return model
    low, high = _bounds(source, cancel_check)
    sites = _sites(low, high, settings)
    hits = _bottom_hits(source, sites, low, high, cancel_check)
    sites, hits = sites[np.isfinite(hits)], hits[np.isfinite(hits)]
    if not len(sites):
        raise ValueError("No support contacts found. Reduce support spacing.")
    shift = np.array([0., 0., settings.height - low[2]])
    supports = _frustums(sites, hits + shift[2] + settings.embed, settings)
    if getattr(source, "mesh_chunks", ()):
        from services.disk_mesh_chunks import DiskMeshChunks

        chunks = DiskMeshChunks()
        for part in iter_model_mesh_parts(source):
            _check_cancel(cancel_check)
            chunks.append(MeshChunk(part.vertices + shift, part.faces))
        chunks.append(supports)
        vertices = np.empty((0, 3), dtype=np.float32)
        faces = np.empty((0, 3), dtype=np.int32)
    else:
        vertices = np.concatenate((source.vertices + shift, supports.vertices))
        faces = np.concatenate((source.faces, supports.faces + len(source.vertices)))
        chunks = ()
    profile = dict(source.profile, **{SUPPORTS_KEY: asdict(settings),
                                     "support_count": len(sites),
                                     "support_stats_excluded": True})
    bounds_low = np.minimum(low + shift, supports.vertices.min(axis=0))
    bounds_high = np.maximum(high + shift, supports.vertices.max(axis=0))
    result = replace(source, vertices=vertices, faces=faces, mesh_chunks=chunks,
                     profile=profile, grid_min=tuple(bounds_low), grid_max=tuple(bounds_high),
                     description=source.description + f" | Conical supports: {len(sites)} (specimen statistics)",
                     display_mesh=None, wall_layer_parts=None, beam_preview_geometry=None,
                     beam_lattice_geometry=None, step_native_source=None, volume_mesh=None,
                     solid_signed_field=None, solid_point_transform=None, solid_field_store=None,
                     raw_field_store=None, threshold_field_store=None, visualization_field=None,
                     field_view_field=None, thickness_field=0., visualization_label="",
                     field_view_label=None, overlay_info=None)
    result._conical_support_source = source
    return result


def _check_cancel(cancel_check):
    if cancel_check and cancel_check():
        from services.model_service_fields import GenerationCancelledError

        raise GenerationCancelledError("Generation cancelled.")


def _bounds(model, cancel_check):
    low, high = np.full(3, np.inf), np.full(3, -np.inf)
    for part in iter_model_mesh_parts(model):
        _check_cancel(cancel_check)
        low = np.minimum(low, part.vertices.min(axis=0))
        high = np.maximum(high, part.vertices.max(axis=0))
    if not np.isfinite([low, high]).all():
        raise ValueError("Generate a surface mesh before adding supports.")
    return low, high


def _sites(low, high, settings):
    counts = np.maximum(1, np.floor((high[:2] - low[:2]) / settings.spacing).astype(int))
    if int(counts[0]) * int(counts[1]) > MAX_SUPPORT_SITES:
        raise ValueError(f"More than {MAX_SUPPORT_SITES} support sites. Increase support spacing.")
    axes = [(low[i] + high[i]) / 2 +
            (np.arange(counts[i]) - (counts[i] - 1) / 2) * settings.spacing for i in range(2)]
    return np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1).reshape(-1, 2)


def _bottom_hits(model, sites, low, high, cancel_check):
    import vtk
    from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray

    hits = np.full(len(sites), np.inf)
    for part in iter_model_mesh_parts(model):
        _check_cancel(cancel_check)
        points = vtk.vtkPoints()
        points.SetData(numpy_to_vtk(np.ascontiguousarray(part.vertices), deep=True))
        cells = vtk.vtkCellArray()
        offsets = np.arange(len(part.faces) + 1, dtype=np.int64) * 3
        cells.SetData(numpy_to_vtkIdTypeArray(offsets, deep=True),
                      numpy_to_vtkIdTypeArray(np.asarray(part.faces, dtype=np.int64).ravel(), deep=True))
        mesh = vtk.vtkPolyData()
        mesh.SetPoints(points)
        mesh.SetPolys(cells)
        locator = vtk.vtkStaticCellLocator()
        locator.SetDataSet(mesh)
        locator.BuildLocator()
        bounds = mesh.GetBounds()
        t, sub = vtk.mutable(0.), vtk.mutable(0)
        for index, (x, y) in enumerate(sites):
            if index % 64 == 0:
                _check_cancel(cancel_check)
            if not (bounds[0] <= x <= bounds[1] and bounds[2] <= y <= bounds[3]):
                continue
            hit, coords = [0., 0., 0.], [0., 0., 0.]
            if locator.IntersectWithLine((x, y, low[2] - 1.), (x, y, high[2] + 1.),
                                         1e-8, t, hit, coords, sub):
                hits[index] = min(hits[index], hit[2])
    return hits


def _frustums(sites, tops, settings):
    sections = 24
    angle = np.arange(sections) * (2 * pi / sections)
    ring = np.column_stack((np.cos(angle), np.sin(angle)))
    vertices, faces = [], []
    for site, top in zip(sites, tops):
        offset = len(vertices)
        bottom = np.column_stack((site + ring * settings.base_diameter / 2, np.zeros(sections)))
        upper = np.column_stack((site + ring * settings.tip_diameter / 2, np.full(sections, top)))
        vertices.extend(np.concatenate((bottom, upper, [[*site, 0.], [*site, top]])))
        for i in range(sections):
            j = (i + 1) % sections
            faces.extend([(offset+i, offset+j, offset+sections+j),
                          (offset+i, offset+sections+j, offset+sections+i),
                          (offset+2*sections, offset+j, offset+i),
                          (offset+2*sections+1, offset+sections+i, offset+sections+j)])
    return MeshChunk(np.asarray(vertices, dtype=np.float32), np.asarray(faces, dtype=np.int32))
