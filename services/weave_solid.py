"""Closed mesh of the union of elliptic or rectangular strand sweeps."""
from collections import Counter
from dataclasses import dataclass
from math import prod

import numpy as np

from core.weave_units import MIN_PITCH_MM, MIN_SIZE_MM
from core.analysis import MeshStats
from core.weave_design import thickness_factor, variable
from core.mesh_vertex_indexing import weld_exact_mesh_vertices
from services.model_entities import GeneratedModel
from services.stl_solid_volume import signed_stl_solid_volume
from services.streamed_mesh_geometry import surface_area
from services.task_cancellation import raise_if_task_cancelled

SECTIONS = ("Circle", "Ellipse", "Square", "Rectangle")


@dataclass(frozen=True)
class SolidSettings:
    section: str = "Circle"
    width: float = 2.
    depth: float = 1.5
    top: float = 100.
    joint: float = 0.
    resolution: int = 5
    mesh_mm: float | None = None
    hollow: bool = False
    wall: float = .5

    def __post_init__(self):
        if (self.section not in SECTIONS or type(self.resolution) is not int or not 4 <= self.resolution <= 12
                or not MIN_SIZE_MM <= self.width <= 10000 or not MIN_SIZE_MM <= self.depth <= 10000
                or not 10 <= self.top <= 400 or not 0 <= self.joint <= 10000):
            raise ValueError("Invalid Weave solid parameters.")
        if type(self.hollow) is not bool or not MIN_SIZE_MM <= self.wall <= 4999:
            raise ValueError("Invalid wall thickness.")
        if self.mesh_mm is not None and (not np.isfinite(self.mesh_mm) or self.mesh_mm <= 0):
            raise ValueError("Invalid mesh spacing.")

    @property
    def pitch(self):
        radius = self.axes.min()*min(1., self.top/100)
        pitch = 2*radius/self.resolution
        if self.hollow and radius > self.wall:
            pitch = min(pitch, self.wall/2, (radius-self.wall)/2)
        return self.mesh_mm or pitch

    @property
    def axes(self):
        return np.array([self.width, self.width if self.section in ("Circle", "Square") else self.depth])/2


def _segments(paths, pitch, cap_radius, cancel):
    """Transport section orientation along each path, splitting long bounding boxes."""
    endpoints = Counter(tuple(p) for path in paths for p in (path[0], path[-1]))
    for path in paths:
        raise_if_task_cancelled(cancel)
        up = None
        lengths = np.linalg.norm(np.diff(path, axis=0), axis=1)
        if not np.any(lengths >= 1e-10):
            continue
        if np.any(lengths < 1e-10):
            path = path[np.r_[True, lengths >= 1e-10]]
            lengths = np.linalg.norm(np.diff(path, axis=0), axis=1)
        arc = np.r_[0., np.cumsum(lengths)]
        # Flat end planes also clip nearby spline samples, whose rounded joins
        # would otherwise protrude past short terminal segments.
        planes = []
        if cap_radius:
            for tip, neighbor in ((path[0], path[1]), (path[-1], path[-2])):
                normal = tip-neighbor
                normal /= np.linalg.norm(normal)
                # Shared wire ends need overlap even when aligned with a grid plane.
                overlap = .25*pitch if endpoints[tuple(tip)] > 1 else 0.
                planes.append((tip, normal, overlap))
        for i, (a, b) in enumerate(zip(path, path[1:])):
            vector = b-a
            length = lengths[i]
            if length < 1e-10:
                continue
            axis = vector/length
            if up is None or abs(axis @ up) > .99999:
                up = np.array([0., 0., 1.]) if abs(axis[2]) < .95 else np.array([0., 1., 0.])
            side = np.cross(up, axis)
            side /= np.linalg.norm(side)
            up = np.cross(axis, side)
            count = max(1, int(np.ceil(length/(18*pitch))))
            for n in range(count):
                first = a + vector*(n/count)
                last = b if n+1 == count else a+vector*((n+1)/count)
                distances = (arc[i]+length*n/count, arc[-1]-arc[i+1]+length*(count-n-1)/count)
                cuts = [(normal, (first-tip) @ normal - overlap)
                        for (tip, normal, overlap), distance in zip(planes, distances)
                        if distance < cap_radius]
                free = (i == 0 and n == 0 and endpoints[tuple(a)] == 1,
                        i == len(lengths)-1 and n+1 == count and endpoints[tuple(b)] == 1)
                yield first, last, axis, side, up, cuts, free



def _dot(coords, direction):
    return coords[0]*direction[0] + coords[1]*direction[1] + coords[2]*direction[2]


def _deposit(field, coords, primitive, spec, z0, gradient, scales=None, bore=None):
    a, b, axis, side, up, cuts, *ends = primitive
    if axis is None:
        value = sum(x*x for x in coords)/(side*.5)**2 - 1
    else:
        along = _dot(coords, axis)
        length = np.linalg.norm(b-a)
        pos = np.clip(along, 0, length)
        scale = 1 + gradient*(a[2]-z0 + pos*axis[2])
        if scales is not None:
            scale = scales[0]+(scales[1]-scales[0])*(pos/length)
        rx, ry = spec.axes
        if bore is not None:
            # Subtract all channels after fusing the strands so crossings stay open.
            ix, iy = rx*scale-spec.wall, ry*scale-spec.wall
            if min(ix.min(), iy.min()) <= 0:
                raise SolidSettingError("Wall too thick for the local section.", "wall")
            u = (_dot(coords, side)/ix)**2
            v = (_dot(coords, up)/iy)**2
            radial = u+v if spec.section in ("Circle", "Ellipse") else np.maximum(u, v)
            start, stop = ends[0]
            extension = spec.joint/2 + spec.pitch
            axial = along - np.clip(along, -extension if start else 0, length + (extension if stop else 0))
            channel = radial + (axial/np.minimum(ix, iy))**2 - 1
            np.minimum(bore, channel, out=bore)
        if spec.section == "Circle":
            distance2 = sum((x-pos*d)**2 for x, d in zip(coords, axis))
            value = distance2/(rx*scale)**2 - 1
        else:
            x2 = (_dot(coords, side)/rx)**2
            y2 = (_dot(coords, up)/ry)**2
            transverse = x2+y2 if spec.section == "Ellipse" else np.maximum(x2, y2)
            value = (transverse + ((along-pos)/min(rx, ry))**2)/scale**2 - 1
        for normal, offset in cuts:
            value = np.maximum(value, (_dot(coords, normal)+offset)/min(rx, ry))
    np.minimum(field, value, out=field)


def _plate(c, x, y, depth, hole, box, direction):
    n = np.cross(x,y)*direction
    length = np.linalg.norm(n)
    if length < 1e-10 or hole >= 2*min(np.linalg.norm(x),np.linalg.norm(y)):
        raise ValueError("Check plate size and bore diameter.")
    n /= length
    inverse = np.linalg.inv(np.column_stack((x,y,n)))
    return c, inverse, depth, hole, box


def _add_plate(field, xyz, plate, padding):
    c, inverse, depth, hole, box = plate
    coords = (xyz[0][:,None,None]-c[0], xyz[1][None,:,None]-c[1], xyz[2][None,None,:]-c[2])
    u,v,z = (_dot(coords,row) for row in inverse)
    outside = np.maximum(abs(u),abs(v))-1 if box else u*u+v*v-1
    distance = np.maximum(outside, abs(z)-depth/2)
    np.minimum(field, distance, out=field)
    if hole:
        # Bore through the union, including the strands crossing the cap.
        r2 = sum(a*a for a in coords)-z*z
        cut = np.minimum((hole/2)**2-r2, depth/2+padding-abs(z))
        np.maximum(field,cut,out=field)


class SolidSettingError(ValueError):
    """A failed mesh constraint with an actionable correction direction."""

    def __init__(self, message, kind, *, limit=None, chunk_option=False):
        super().__init__(message)
        self.kind = kind
        self.limit = limit
        self.chunk_option = chunk_option


def prepare_grid(paths, spec, *, chunked, cancel, welds, design, plates):
    """Check the same limits for generation and proposed edits before allocating a field."""
    raise_if_task_cancelled(cancel)
    paths = [np.asarray(p, dtype=float) for p in paths]
    if not paths or any(p.ndim != 2 or p.shape[1] != 3 or len(p) < 2 for p in paths):
        raise ValueError("Add at least one strand before creating a solid.")
    points = np.concatenate(paths)
    if not np.isfinite(points).all():
        raise ValueError("Strand coordinates must be finite.")
    lo, hi = points.min(axis=0), points.max(axis=0)
    base_z = lo[2]
    ratio = spec.top/100
    gradient = (ratio-1)/(hi[2]-lo[2]) if hi[2] > lo[2] else 0.
    axes = spec.axes
    pitch = spec.pitch
    radius = np.linalg.norm(axes)*max(1., ratio)
    scales = None
    if pitch < MIN_PITCH_MM:
        raise ValueError("Mesh spacing too small. Check the wall thickness.")
    if design and variable(design):
        stride = max(2*pitch, min(.01, spec.axes.min()/4))
        sample_count = 0
        refined = []
        for path in paths:
            lengths = np.linalg.norm(np.diff(path,axis=0),axis=1)
            if lengths.max(initial=0) <= stride:
                refined.append(path)
                continue
            counts = np.clip(np.ceil(lengths/stride),1,256).astype(int)
            sample_count += int(counts.sum())
            if sample_count > 1500000:
                raise SolidSettingError("Too many variable-section samples. Reduce divisions or resolution.", "coarse")
            refined.append(np.vstack([*(np.linspace(a,b,n,endpoint=False)
                                       for a,b,n in zip(path,path[1:],counts)),path[-1]]))
        paths = refined
        samples = np.concatenate(paths)
        values = thickness_factor(samples,design,(lo,hi))*(1+gradient*(samples[:,2]-lo[2]))
        values = np.clip(values, *np.asarray(design["limits"])/spec.width)
        if spec.mesh_mm is None:
            pitch = min(pitch, 2*axes.min()*values.min()/spec.resolution)
        radius = np.linalg.norm(axes)*values.max()
        scales = (lo.copy(),hi.copy())
    if spec.hollow:
        smallest = axes.min()*(values.min() if scales is not None else min(1., ratio))
        if spec.wall >= smallest:
            raise SolidSettingError("Wall must be less than half the smallest strand dimension.", "wall", limit=smallest)
        limit = min(spec.wall, smallest-spec.wall)/2
        if spec.mesh_mm is not None and pitch > limit + 1e-10:
            raise SolidSettingError(f"Hollow section requires mesh spacing <= {limit:g} mm.", "fine", limit=limit)
        pitch = min(pitch, limit)
    for c,x,y,depth,hole,box,direction in plates:
        pad = abs(x)+abs(y)+depth/2
        lo,hi = np.minimum(lo,c-pad),np.maximum(hi,c+pad)
        if spec.mesh_mm is None:
            pitch = min(pitch, depth/spec.resolution)
        elif depth < pitch:
            raise SolidSettingError("Plate thinner than mesh spacing.", "fine", limit=depth)
    if pitch < MIN_PITCH_MM:
        raise ValueError("Mesh spacing too small. Check local thickness.")
    plates = [_plate(*p) for p in plates]
    weld_points, diameter = welds if spec.joint and welds is not None else ([], 0.)
    if spec.joint and welds is not None and (not MIN_SIZE_MM <= diameter <= 10000 or not np.isfinite(weld_points).all()):
        raise ValueError("Invalid weld dimensions")
    margin = max(radius, spec.joint/2, diameter/2) + 2.5*pitch
    origin = lo-margin
    shape = tuple(int(np.ceil(n/pitch))+1 for n in hi+margin-origin)
    nx, ny, nz = shape
    slab = min(48, nz-1) if chunked else nz-1
    plane = nx*ny*(2 if spec.hollow else 1)
    if prod(shape) > 600_000_000 or plane*(slab+1) > 72_000_000:
        chunk_option = not chunked and prod(shape) <= 600_000_000 and plane*49 <= 72_000_000
        message = "Grid too large. Increase strand thickness or reduce resolution."
        if chunk_option:
            message += " You can also enable Chunked Mode."
        raise SolidSettingError(message, "grid", chunk_option=chunk_option)
    if max(axes)/pitch*max(1., ratio) > 60 or max(spec.joint, diameter)/pitch > 120:
        raise SolidSettingError("Section or joint too large for this grid. Reduce the size ratio or resolution.", "coarse")
    return (paths, plates, weld_points, diameter, base_z, gradient, ratio, radius,
            scales, pitch, origin, shape, slab)


def build_weave_solid(paths, spec, *, chunked=False, cancel=None, progress=None, welds=None, design=None, plates=(), reference_body=None):
    """Evaluate a common negative-inside field so intersecting paths share one boundary."""
    from skimage.measure import marching_cubes
    (paths, plates, weld_points, diameter, base_z, gradient, ratio, radius,
     scales, pitch, origin, shape, slab) = prepare_grid(
        paths, spec, chunked=chunked, cancel=cancel, welds=welds, design=design, plates=plates)
    nx, ny, nz = shape
    primitives = list(_segments(paths, pitch, 0. if spec.joint else radius, cancel))
    if not primitives:
        raise ValueError("No non-zero length strands.")
    if scales is not None:
        pts = np.array([p[:2] for p in primitives]).reshape(-1,3)
        factors = thickness_factor(pts,design,scales)*(1+gradient*(pts[:,2]-base_z))
        scales = np.clip(factors,*np.asarray(design["limits"])/spec.width).reshape(-1,2)
    if spec.joint:
        ends = np.unique(np.concatenate([p[[0, -1]] for p in paths]), axis=0)
        primitives.extend((a, a, None, spec.joint, None, ()) for a in ends)
    primitives.extend((a, a, None, diameter, None, ()) for a in weld_points)
    bounds = []
    strand_pad = max(radius, spec.joint/2) if spec.hollow else radius
    for a, b, axis, side, *_ in primitives:
        pad = (strand_pad if axis is not None else side/2) + pitch
        start = np.maximum(0, np.floor((np.minimum(a, b)-pad-origin)/pitch).astype(int))
        stop = np.minimum(shape, np.ceil((np.maximum(a, b)+pad-origin)/pitch).astype(int)+1)
        bounds.append((start, stop))
    xyz = [o + np.arange(n)*pitch for o, n in zip(origin, shape)]
    blocks, triangles = [], []
    count = 0
    slices = np.zeros(nz)
    for first in range(0, nz-1, slab):
        last = min(nz-1, first+slab)
        field = np.full((nx, ny, last-first+1), 10., dtype=np.float32)
        bore = np.full_like(field, 10.) if spec.hollow else None
        for index, (primitive, (start, stop)) in enumerate(zip(primitives, bounds)):
            if index % 128 == 0:
                raise_if_task_cancelled(cancel)
                if progress:
                    progress(f"Weave  {int(85*(first+(last-first)*index/len(primitives))/(nz-1))}%")
            if start[2] > last or stop[2] <= first:
                continue
            i, j, k = start
            r, s, t = stop
            k, t = max(k, first), min(t, last+1)
            a = primitive[0]
            coords = (xyz[0][i:r, None, None]-a[0], xyz[1][None, j:s, None]-a[1],
                      xyz[2][None, None, k:t]-a[2])
            region = np.s_[i:r, j:s, k-first:t-first]
            _deposit(field[region], coords, primitive, spec, base_z, gradient,
                     scales[index] if scales is not None and index < len(scales) else None,
                     bore[region] if bore is not None else None)
        if bore is not None:
            np.negative(bore, out=bore)
            np.maximum(field, bore, out=field)
            del bore
        for plate in plates:
            for k in range(first,last+1,8):
                stop_z = min(last+1,k+8)
                _add_plate(field[:,:,k-first:stop_z-first], (*xyz[:2],xyz[2][k:stop_z]), plate, max(radius,spec.joint/2,diameter/2))
        slices[first:last+1] = np.count_nonzero(field < 0, axis=(0,1))*pitch**2
        raise_if_task_cancelled(cancel)
        if field.min() >= 0:
            continue
        # Avoid triangles collapsing onto exact lattice samples at STL precision.
        field[np.abs(field) < .001] = .001
        if field.min() >= 0:
            continue
        vertices, faces, _, _ = marching_cubes(field, 0., allow_degenerate=False)
        vertices[:, 2] += first
        blocks.append(vertices)
        triangles.append(faces+count)
        count += len(vertices)
        if count > 3_000_000:
            raise SolidSettingError("Too many triangles. Reduce resolution or increase thickness.", "triangles")
    if not blocks:
        raise ValueError("No solid surface found.")
    if progress:
        progress("Weave  90%")
    raise_if_task_cancelled(cancel)
    vertices = (np.concatenate(blocks).astype(float)*pitch + origin).astype(np.float32)
    faces = np.concatenate(triangles).astype(np.int32)
    vertices, faces = weld_exact_mesh_vertices(vertices, faces)
    volume = signed_stl_solid_volume(vertices, faces)
    if not volume:
        raise SolidSettingError("Surface did not pass the closed mesh check. Try another resolution.", "fine")
    if volume < 0:
        faces = faces[:, ::-1].copy()
        volume = -volume
    raise_if_task_cancelled(cancel)
    area = surface_area(vertices, faces)
    lower, upper = vertices.min(axis=0), vertices.max(axis=0)
    if reference_body is None:
        # Standalone strand calls have no parent surface. Keep the legacy envelope explicit.
        section_area = np.full(nz,np.prod((upper-lower)[:2]))
        reference_volume = float(np.prod(upper-lower))
        body_name = "strand_bounds"
    else:
        from core.weave_volume import reference
        reference_volume,section_area = reference(levels=xyz[2],**reference_body)
        body_name = reference_body["shape"]
    if not np.isfinite(reference_volume) or reference_volume <= 0:
        raise ValueError("Invalid nominal volume.")
    density = volume / reference_volume
    valid = section_area > 1e-10*section_area.max()
    sections = slices[valid]/section_area[valid]
    import trimesh
    check = trimesh.Trimesh(vertices,faces,process=False)
    if not check.is_watertight or not check.is_winding_consistent:
        raise SolidSettingError("Open or inconsistent surface. Refine the mesh.", "fine")
    return GeneratedModel(
        vertices=vertices, faces=faces, stats=MeshStats(density, max(0.,1-density), volume, area),
        thickness_field=spec.width, visualization_field=None, visualization_label="",
        title="Weave", description=f"Weave / {spec.section}",
        profile={"reference_volume":reference_volume,"reference_shape":body_name,
                 "section_density": sections.tolist(), "section_z": xyz[2][valid].tolist(),
                 "reference_areas":section_area[valid].tolist(),
                 "weave": vars(spec).copy(), "mesh_pitch": float(pitch), "strand_count": len(paths),
                 "mesh_topology": {"watertight": True, "winding_consistent": True}},
        grid_min=tuple(map(float, lower)), grid_max=tuple(map(float, upper)), grid_shape=shape,
    )
