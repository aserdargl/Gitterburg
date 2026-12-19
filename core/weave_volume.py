"""Nominal body bounded by the Weave generating surface, independent of strand count."""

import numpy as np
from .weave_sketch import transform
from scipy.special import gamma
from scipy.integrate import simpson
from .weave_design import frame
from .weave_ffd import warp
from .weave_refinement import pull_mesh
from .weave_shape import axis_active, default_profile, deform
from .weave_surfaces import surface_xyz
from .weave_wrap import sampler


def reference(
    shape,
    size,
    levels,
    *,
    axis="Z",
    profile=None,
    polar=(0, 0),
    exponent=0.65,
    waist=55,
    wrap=None,
    sketch=None,
    cage=None,
):
    """Return volume in mm3 and transverse reference areas at world Z in mm."""
    profile = profile or default_profile()
    order, dims = frame(shape, size, axis)
    x, y, z = size
    h = frame(shape, size, "Z")[1][2]
    r = x / 2
    levels = np.asarray(levels, float)
    lo, hi = -h / 2, h / 2
    if shape == "Sphere":
        lo, hi = -r * np.cos(np.radians(polar[0])), r * np.cos(np.radians(polar[1]))
    changed = any(row[1:] != [100, 100, 0] for row in profile["sections"])
    stack = [row for row in profile["stack"] if row[-1] and row[1]]
    if (
        sketch is not None
        or cage is not None
        or axis_active(profile)
        or any(row[0] == "Bend" for row in stack)
        or (axis != "Z" and (changed or stack))
        or (shape == "Wrap" and wrap["scan_on"])
    ):
        return _surface_measure(shape, size, levels, order, dims, profile, polar, exponent, waist, wrap, cage, sketch)

    def area(t):
        s = 2 * t / h
        if shape in ("Box", "Cube"):
            a = np.full_like(t, x * (y if shape == "Box" else x))
        elif shape == "Sphere":
            a = np.pi * (r * r - t * t)
        elif shape == "Torus":
            a = 2 * np.pi * (x + y) * np.sqrt(np.maximum(0, (y / 2) ** 2 - t * t))
        elif shape == "Capsule":
            a = np.pi * (r * r - np.maximum(abs(t) - z / 2, 0) ** 2)
        elif shape == "Cone":
            a = np.pi * r * r * ((1 - s) / 2) ** 2
        elif shape == "Hyperboloid":
            w = (waist / 100) ** 2
            a = np.pi * r * r * (w + (1 - w) * s * s)
        elif shape == "Superellipsoid":
            a = (
                x
                * y
                * gamma(1 + exponent / 2) ** 2
                / gamma(1 + exponent)
                * np.maximum(0, 1 - abs(s) ** (2 / exponent)) ** exponent
            )
        elif shape == "Wrap":
            a = (
                np.pi
                * (r + wrap["offset"])
                * (y / 2 + wrap["offset"])
                * np.interp(s, [-1, 1], [wrap["sweep"], wrap["upper"]])
                / 360
            )
        else:
            a = np.full_like(t, np.pi * r * r)
        if changed or stack:
            # Signed area of the transformed transverse unit square. Translation
            # and in-plane rotation have no effect on the determinant.
            q = np.zeros((3, len(t), 3))
            q[:, :, 2] = t
            q[1, :, 0] = q[2, :, 1] = 1
            c, u, v = deform(q.reshape(-1, 3), h, profile).reshape(q.shape)
            a *= np.cross(u - c, v - c)[:, 2]
        return np.where((t >= lo) & (t <= hi), np.maximum(a, 0), 0)

    if not changed and not stack and shape == "Torus":
        volume = 2 * np.pi**2 * ((x + y) / 2) * (y / 2) ** 2
    elif not changed and not stack and shape == "Superellipsoid":
        volume = x * y * z * gamma(1 + exponent / 2) ** 3 / gamma(1 + 3 * exponent / 2)
    elif not changed and not stack and shape == "Capsule":
        volume = np.pi * r * r * (z + 4 * r / 3)
    else:
        t = np.linspace(lo, hi, 8193 if changed or stack else 3)
        volume = simpson(area(t), x=t)
    return float(volume), area(levels)


def _body_patches(shape, size, polar, exponent, waist, wrap, n):
    x, y, z = size
    u = np.linspace(0, 1, n + 1)[:, None]
    v = np.linspace(0, 1, n + 1)[None, :]
    if shape in ("Cube", "Box"):
        corners = np.array([[1, -1], [1, 1], [-1, 1], [-1, -1], [1, -1]])
        xy = np.column_stack([np.interp(4 * u[:, 0], np.arange(5), col) for col in corners.T])
        grid = np.zeros((n + 1, n + 1, 3))
        grid[:, :, :2] = xy[:, None, :] * np.array([x, x if shape == "Cube" else y]) / 2
        grid[:, :, 2] = (v - 0.5) * (x if shape == "Cube" else z)
    elif shape == "Wrap":
        grid = sampler(size, wrap)(u, v)
    else:
        if shape == "Sphere":
            v = (polar[0] + (180 - sum(polar)) * v) / 180
            shape = "Superellipsoid"
            size = (x, x, x)
            exponent = 1
        grid = surface_xyz(shape, size, 2 * np.pi * u, v, exponent, waist)

    yield grid
    if shape == "Torus":
        return
    # Subdivide end faces and radial seams as the map may curve them.
    for rim in (grid[:, 0], grid[::-1, -1]):
        cap = np.repeat(rim[:, None, :], n // 4 + 1, axis=1)
        cap[:, :, :2] *= np.linspace(0, 1, n // 4 + 1)[None, :, None]
        yield cap
    if shape == "Wrap":
        for edge in (grid[0], grid[-1, ::-1]):
            side = np.repeat(edge[None, :, :], n // 4 + 1, axis=0)
            side[:, :, :2] *= np.linspace(0, 1, n // 4 + 1)[:, None, None]
            yield side


def _transform_body(points, order, dims, profile, cage, sketch):
    p = deform(points[:, order], dims[2], profile)[:, np.argsort(order)]
    p = transform(p, sketch)
    return warp(p, *cage) if cage is not None else p


def body_mesh(
    shape, size, *, axis="Z", profile=None, polar=(0, 0), exponent=0.65, waist=55, wrap=None, cage=None, sketch=None, n=48
):
    """Preview the same closed parent surface that defines the nominal volume."""
    import trimesh

    order, dims = frame(shape, size, axis)
    # Weld seams before deformation so even coincident moved nodes stay distinct.
    vertices, faces = [], []
    offset = 0
    for g in _body_patches(shape, size, polar, exponent, waist, wrap, n):
        ids = np.arange(g.size // 3).reshape(g.shape[:2]) + offset
        a, b, c, d = [p.ravel() for p in (ids[:-1, :-1], ids[1:, :-1], ids[1:, 1:], ids[:-1, 1:])]
        faces.extend([np.column_stack((a, b, c)), np.column_stack((a, c, d))])
        vertices.append(g.reshape(-1, 3))
        offset += ids.size
    mesh = trimesh.Trimesh(np.vstack(vertices), np.vstack(faces))
    # Preserve the generating patch (wall, bottom, top) through face filtering.
    mesh.face_attributes["patch"] = np.repeat(
        np.arange(len(vertices)), [len(a) + len(b) for a, b in zip(faces[::2], faces[1::2])]
    )
    mesh.update_faces(mesh.nondegenerate_faces())
    mesh.remove_unreferenced_vertices()
    pulls = cage[2] if cage is not None and len(cage) > 2 else ()
    lattice = cage[:2] if cage is not None else None
    mesh.vertices = _transform_body(mesh.vertices, order, dims, profile or default_profile(), lattice, sketch)
    for stroke in pulls:
        mesh = pull_mesh(mesh, stroke)
    return mesh


def _surface_measure(shape, size, levels, order, dims, profile, polar, exponent, waist, wrap, cage, sketch):
    """Integrate oriented surface triangles after 3D deformation, closing open rims virtually."""
    volume = 0.0
    areas = np.zeros_like(levels)
    for grid in _body_patches(shape, size, polar, exponent, waist, wrap, 256):
        g = _transform_body(grid.reshape(-1, 3), order, dims, profile, cage, sketch).reshape(grid.shape)
        a, b, c, d = [p.reshape(-1, 3) for p in (g[:-1, :-1], g[1:, :-1], g[1:, 1:], g[:-1, 1:])]
        for p, q, r in ((a, b, c), (a, c, d)):
            projected = np.cross(q - p, r - p)[:, 2] / 2
            heights = np.sort(np.stack([p[:, 2], q[:, 2], r[:, 2]]), axis=0)
            volume += np.sum(projected * heights.mean(axis=0))
            areas += _sections(levels, heights, projected)
    if not np.isfinite(volume) or volume <= 0:
        raise ValueError("Invalid reference body. Check deformation and profile.")
    return float(volume), np.maximum(0, areas)


def _sections(levels, heights, projected):
    # Fraction of each projected triangle above a plane is piecewise quadratic.
    # Accumulate full triangles by prefix sum, evaluating only straddling triangles.
    a, b, c = heights
    i, j = np.searchsorted(levels, [a, c], side="left")
    out = np.bincount(i, weights=projected, minlength=len(levels) + 1)[::-1].cumsum()[::-1][1:]
    active = np.flatnonzero(i < j)
    while len(active):
        k = active
        t = levels[i[k]]
        low, mid, high = heights[:, k]
        with np.errstate(divide="ignore", invalid="ignore"):
            fraction = np.where(
                t < mid,
                1 - (t - low) ** 2 / ((mid - low) * (high - low)),
                (high - t) ** 2 / ((high - mid) * (high - low)),
            )
        np.add.at(out, i[k], projected[k] * fraction)
        i[k] += 1
        active = k[i[k] < j[k]]
    return out
