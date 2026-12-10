"""Reversible build-plate supports for triangle meshes, including disk chunks."""

from dataclasses import asdict, dataclass, replace
from math import pi, sqrt
from numbers import Integral

import numpy as np

from services.conical_support_base_section import (
    TPMS_BASE_SECTION_KEY, bottom_section, section_candidates, section_material,
)
from services.conical_support_sites import contact_candidates, spread_sites
from services.mesh_chunk import MeshChunk
from services.model_mesh_parts import iter_model_mesh_parts

SUPPORTS_KEY = "conical_supports"
SUPPORT_REQUEST_KEY = "conical_support_request"
DELETED_SUPPORT_COUNT_KEY = "deleted_support_count"
MAX_SUPPORT_SITES = 4096
SUPPORT_SECTIONS = 24


@dataclass(frozen=True)
class SupportSettings:
    height: float = 5.0
    base_diameter: float = 2.0
    tip_diameter: float = 0.5
    spacing: float = 5.0
    count: int = 0

    def validate(self):
        values = (self.height, self.base_diameter, self.tip_diameter, self.spacing)
        if not np.isfinite(values).all() or min(values) <= 0:
            raise ValueError("Support dimensions must be finite and greater than zero.")
        if not isinstance(self.count, Integral) or not 0 <= self.count <= MAX_SUPPORT_SITES:
            raise ValueError(f"Support count must be between 0 (Auto) and {MAX_SUPPORT_SITES}.")

    def fit(self, extent):
        """Fit preferred dimensions to the specimen and the site budget."""
        short, long = sorted(map(float, extent[:2]))
        if short <= 0:
            raise ValueError("The surface mesh needs a nonzero XY footprint for supports.")
        base = min(self.base_diameter, short / 5)
        budget_spacing = np.nextafter(
            max(sqrt(short * long / MAX_SUPPORT_SITES), long / MAX_SUPPORT_SITES), np.inf,
        )
        return replace(
            self,
            height=min(self.height, max(extent)),
            base_diameter=base,
            tip_diameter=min(self.tip_diameter, base, short / 20),
            spacing=max(min(self.spacing, long / 2), base * 1.1, budget_spacing),
        )


def support_source(model):
    return getattr(model, "_conical_support_source", model)


@dataclass(frozen=True)
class SupportPlacement:
    settings: SupportSettings
    sites: np.ndarray
    tops: np.ndarray
    shift: np.ndarray
    low: np.ndarray
    high: np.ndarray
    mesh: MeshChunk | None = None


def editable_supports(model):
    """Return the placements of the supports on this generated specimen."""
    return getattr(model, "_support_placement", None)


def support_at_triangle(model, triangle):
    """Identify a support from the vertices of a picked mesh triangle."""
    placement = editable_supports(model)
    if placement is None:
        return None
    points = np.asarray(triangle)
    if points.shape != (3, 3):
        return None
    settings = placement.settings
    centers = placement.sites
    # A support's base is its widest section. Only test nearby rings.
    tolerance = 1e-6 + np.max(np.abs(points)) * np.finfo(np.float32).eps
    delta = np.abs(centers - points[0, :2])
    nearby = np.flatnonzero(np.all(delta <= settings.base_diameter / 2 + tolerance, axis=1))
    ring = _support_ring()
    faces = _frustum_faces()
    for index in nearby:
        vertices = _frustum_vertices(centers[index], placement.tops[index], settings, ring)
        matches = np.all(np.abs(points[:, None, None] - vertices[faces][None, :]) <= tolerance, axis=-1)
        if np.any(np.all(np.any(matches, axis=-1), axis=0)):
            return int(index)
    return None


def remove_conical_support(model, index):
    """Remove exactly one generated support, leaving the other placements fixed."""
    placement = editable_supports(model)
    if placement is None or not 0 <= index < len(placement.sites):
        return model
    remaining = replace(placement, sites=np.delete(placement.sites, index, axis=0),
                        tops=np.delete(placement.tops, index))
    return _assemble_supports(support_source(model), model.profile[SUPPORT_REQUEST_KEY], remaining,
                              deleted=model.profile.get(DELETED_SUPPORT_COUNT_KEY, 0) + 1)


def add_conical_supports(model, settings, cancel_check=None, *, contact_points=()):
    """Support the points where the specimen would rest on a level plate.

    Flat-bottomed TPMS uses the nominal material section and seats tips on its
    extracted cap. Other meshes use their lowest plane. Manually selected
    contact points can be above the base.
    Never consolidate disk meshes or enable Chunked Mode implicitly.
    """
    source = support_source(model)
    if not settings:
        return source
    if isinstance(settings, dict):
        # Older projects stored a penetration depth.
        options = {key: value for key, value in settings.items() if key != "embed"}
        settings = SupportSettings(**options)
    settings.validate()
    requested = asdict(settings)
    if not contact_points and model.profile.get(SUPPORT_REQUEST_KEY) == requested:
        return model
    low, high = _bounds(source, cancel_check)
    settings = settings.fit(high - low)
    shift = np.array([0., 0., settings.height - low[2]])
    if source.profile.get(TPMS_BASE_SECTION_KEY):
        sites, contact_z, settings = _tpms_contact_supports(source, low, high, settings, cancel_check)
        tops = contact_z + shift[2]
    else:
        sites, settings = _contact_supports(source, low, high, settings, cancel_check)
        if not len(sites) and not contact_points:
            raise ValueError("No mesh contacts found on the specimen's lowest plane.")
        tops = np.full(len(sites), settings.height)
    if contact_points:
        points = np.asarray(contact_points)
        # The manual contact takes precedence over a nearby automatic support.
        separation = np.linalg.norm(sites[:, None, :] - points[None, :, :2], axis=2)
        keep = (separation >= settings.base_diameter).all(axis=1)
        sites = np.vstack((sites[keep], points[:, :2]))
        tops = np.concatenate((tops[keep], points[:, 2] + shift[2]))
    placement = SupportPlacement(settings, sites, tops, shift, low, high)
    return _assemble_supports(source, requested, placement, cancel_check=cancel_check)


def _assemble_supports(source, requested, placement, *, deleted=0, cancel_check=None):
    settings, sites, tops = placement.settings, placement.sites, placement.tops
    profile = dict(source.profile, **{SUPPORTS_KEY: asdict(settings),
                                     SUPPORT_REQUEST_KEY: requested,
                                     "support_count": len(sites),
                                     "support_stats_excluded": True})
    if deleted:
        profile[DELETED_SUPPORT_COUNT_KEY] = deleted
    if not len(sites):
        result = replace(source, profile=profile)
        result._conical_support_source = source
        result._support_placement = placement
        return result
    shift = placement.shift
    supports = _frustums(sites, tops, settings)
    placement = replace(placement, mesh=supports)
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
    bounds_low = np.minimum(placement.low + shift, supports.vertices.min(axis=0))
    bounds_high = np.maximum(placement.high + shift, supports.vertices.max(axis=0))
    result = replace(source, vertices=vertices, faces=faces, mesh_chunks=chunks,
                     profile=profile, grid_min=tuple(bounds_low), grid_max=tuple(bounds_high),
                     description=source.description + f" | Conical supports: {len(sites)} (specimen statistics)",
                     display_mesh=None, wall_layer_parts=None, beam_preview_geometry=None,
                     step_native_source=None,
                     solid_signed_field=None, solid_point_transform=None, solid_field_store=None,
                     tpms_support_section=None,
                     raw_field_store=None, threshold_field_store=None, visualization_field=None,
                     field_view_field=None, thickness_field=0., visualization_label="",
                     field_view_label=None, overlay_info=None)
    result._conical_support_source = source
    result._support_placement = placement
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
    axes = [(low[i] + high[i]) / 2 +
            (np.arange(counts[i]) - (counts[i] - 1) / 2) * settings.spacing for i in range(2)]
    return np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1).reshape(-1, 2)


def _contact_supports(model, low, high, settings, cancel_check):
    def check_cancel():
        _check_cancel(cancel_check)

    bottom = low[2]
    # Extracted meshes can retain float32 rounding after conversion to float64.
    tolerance = float(np.spacing(np.float32(max(abs(bottom), high[2] - bottom))))
    candidate_count = settings.count
    if not settings.count:
        sites = _sites(low, high, settings)
        hits = _bottom_hits(model, sites, bottom - settings.height, high[2] + 1., cancel_check)
        contacts = sites[np.abs(hits - bottom) <= tolerance]
        if len(contacts):
            return contacts, settings
        candidate_count = len(sites)

    candidates = contact_candidates(
        lambda: iter_model_mesh_parts(model), bottom, tolerance, candidate_count, check_cancel,
    )
    count = settings.count or MAX_SUPPORT_SITES
    minimum_spacing = 0. if settings.count else settings.spacing
    indices, separation = spread_sites(candidates, count, check_cancel, minimum_spacing)
    sites = candidates[indices]
    return sites, _fit_contact_spacing(settings, separation)


def _fit_contact_spacing(settings, separation):
    if settings.count and np.isfinite(separation):
        base = min(settings.base_diameter, separation / 1.1)
        settings = replace(settings, spacing=separation, base_diameter=base,
                           tip_diameter=min(settings.tip_diameter, base))
    return settings


def _tpms_contact_supports(model, low, high, settings, cancel_check):
    def check_cancel():
        _check_cancel(cancel_check)

    check_cancel()
    section, _ = bottom_section(model)
    lower, upper = np.asarray(model.grid_min), np.asarray(model.grid_max)
    ceiling = lower[2]
    plate = low[2] - settings.height
    grid = _sites(lower, upper, settings) if not settings.count else np.empty((0, 2))
    size = settings.count or len(grid)
    if section is None:
        candidates = contact_candidates(
            lambda: iter_model_mesh_parts(model), lower[2], 0., size, check_cancel, cap_ceiling=ceiling,
        )
    else:
        candidates = section_candidates(section, lower[:2], upper[:2], size)
    candidates = np.vstack((grid, candidates))
    material = section_material(section, candidates, lower[:2], upper[:2])
    candidates = candidates[material]
    hits = _bottom_hits(model, candidates, plate, high[2] + 1., cancel_check)
    cap = hits <= ceiling
    sites, heights = candidates[cap], hits[cap]
    if not settings.count and len(sites):
        drawn = np.count_nonzero(cap[:np.count_nonzero(material[:len(grid)])])
        if drawn:
            sites, heights = sites[:drawn], heights[:drawn]
        else:
            indices, _ = spread_sites(sites, MAX_SUPPORT_SITES, check_cancel, settings.spacing)
            sites, heights = sites[indices], heights[indices]
    elif settings.count:
        indices, separation = spread_sites(sites, settings.count, check_cancel)
        settings = _fit_contact_spacing(settings, separation)
        sites, heights = sites[indices], heights[indices]

    if len(sites):
        rim = sites[:, None, :] + _support_ring() * settings.tip_diameter / 2
        rim_hits = _bottom_hits(model, rim.reshape(-1, 2), plate, high[2] + 1., cancel_check)
        heights = np.minimum(heights, rim_hits.reshape(len(sites), SUPPORT_SECTIONS).min(axis=1))
    return sites, heights, settings


def _bottom_hits(model, sites, plate_z, ray_end, cancel_check):
    import vtk
    from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray

    hits = np.full(len(sites), np.inf)
    if not len(sites):
        return hits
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
        inside = np.all((sites >= np.array(bounds)[[0, 2]])
                        & (sites <= np.array(bounds)[[1, 3]]), axis=1)
        for checked, index in enumerate(np.flatnonzero(inside)):
            if checked % 64 == 0:
                _check_cancel(cancel_check)
            x, y = sites[index]
            hit, coords = [0., 0., 0.], [0., 0., 0.]
            if locator.IntersectWithLine((x, y, plate_z), (x, y, ray_end),
                                         1e-8, t, hit, coords, sub):
                hits[index] = min(hits[index], hit[2])
    return hits


def _support_ring():
    angle = np.arange(SUPPORT_SECTIONS) * (2 * pi / SUPPORT_SECTIONS)
    return np.column_stack((np.cos(angle), np.sin(angle)))


def _frustum_vertices(site, top, settings, ring):
    sections = len(ring)
    bottom = np.column_stack((site + ring * settings.base_diameter / 2, np.zeros(sections)))
    upper = np.column_stack((site + ring * settings.tip_diameter / 2, np.full(sections, top)))
    return np.concatenate((bottom, upper, [[*site, 0.], [*site, top]]))


def _frustum_faces():
    sections = SUPPORT_SECTIONS
    faces = []
    for i in range(sections):
        j = (i + 1) % sections
        faces.extend([(i, j, sections + j), (i, sections + j, sections + i),
                      (2 * sections, j, i), (2 * sections + 1, sections + i, sections + j)])
    return np.asarray(faces, dtype=np.int32)


def _frustums(sites, tops, settings):
    ring = _support_ring()
    template = _frustum_faces()
    vertices, faces = [], []
    for site, top in zip(sites, tops):
        offset = len(vertices)
        vertices.extend(_frustum_vertices(site, top, settings, ring))
        faces.append(template + offset)
    return MeshChunk(np.asarray(vertices, dtype=np.float32), np.concatenate(faces))
