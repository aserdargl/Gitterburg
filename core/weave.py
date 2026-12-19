"""Indexed surface networks in millimetres, independent of the viewport."""
from itertools import product
from math import cos, sin, pi

import numpy as np

from .weave_density import redistribute
from .weave_helical import fill_transitions, helices
from .weave_caps import check_layout, disk as density_disk, rectangle
from .weave_surfaces import CAP_COUNT, cap_pattern, checked_caps
from .weave_surfaces import DEFAULT_TILE, HELICAL, INTERLACED, SURFACES, over, surface_grid, surface_xyz


def network(shape, size, divisions, pattern, *, density=None, profile=None,
            exponent=.65, waist=55, tile=DEFAULT_TILE, lift=9, caps=None, cap_layout=None,
            wall=True, volume=False, intersections=None, sides=None, polar=(0,0), rings=None, wrap=None):
    """Weld faces by grid index, including the seam and both poles."""
    nodes, edges, crossings = {}, set(), []
    helical = pattern == HELICAL
    crossing_cells = []
    flat_crossings = []
    if caps is None:
        caps = ("Auto",) * CAP_COUNT.get(shape, 0)
    ends = [cap_pattern(shape, pattern, mode) for mode in checked_caps(shape, caps)]

    if cap_layout is None:
        cap_layout = [None] * len(ends)
    check_layout(shape, size, cap_layout)

    if (volume or not wall) and shape != "Cylinder":
        raise ValueError("Cylinder required")
    if not volume and not wall and all(mode == "Open" for mode in ends):
        raise ValueError("Select at least one face")

    def node(key, xyz):
        if key not in nodes:
            nodes[key] = (len(nodes), xyz)
        return nodes[key][0]

    def connect(a, b):
        if a != b:
            edges.add(tuple(sorted((a, b))))

    def patch(u, v, point, pattern=pattern, flat=False, offset=0, skip=None):
        for i, j in product(range(u), range(v)):
            if skip is not None and skip[i, j]:
                continue
            a, b = point(i, j), point(i + 1, j)
            c, d = point(i + 1, j + 1), point(i, j + 1)
            if pattern == "Nodes":
                continue
            if (intersections is not None and len({a, b, c, d}) == 4
                    and (pattern in INTERLACED or pattern == "Cross")):
                intersections.append((tuple(sorted((a, c))), tuple(sorted((b, d)))))
            if len({a, b, c, d}) < 4:
                for pair in ((a, b), (b, c), (c, d), (d, a)):
                    connect(*pair)
            elif pattern in INTERLACED:
                connect(a, c)
                connect(b, d)
                if not flat:
                    crossing_cells.append((i, j))
                target = flat_crossings if flat else crossings
                target.append((a, b, c, d, 1 if over(pattern, i, j+offset, tile) else -1))
            elif pattern in ("Spiral R", "Spiral L", "Chevron"):
                connect(a, b)
                connect(d, c)
                forward = pattern == "Spiral R" or (pattern == "Chevron" and j % 2 == 0)
                connect(*((a, c) if forward else (b, d)))
            else:
                for pair in ((a, b), (b, c), (c, d), (d, a)):
                    connect(*pair)
                if pattern == "Cross":
                    connect(a, c)
                    connect(b, d)
                elif pattern == "Triangles":
                    connect(*((a, c) if (i+j) % 2 else (b, d)))

    def bands(counts,point,mode=pattern):
        from .weave_caps import bridge
        if len(set(counts))==1:
            patch(counts[0],len(counts)-1,point,mode)
            return
        for j,(a,b) in enumerate(zip(counts,counts[1:])):
            if a==b:
                patch(a,1,lambda i,k:point(i,j+k),mode,offset=j)
                continue
            first=[point(i,j) for i in range(a+1)]
            last=[point(i,j+1) for i in range(b+1)]
            if mode!="Nodes":
                bridge(first,last,connect)
                for loop in (first,last):
                    for left,right in zip(loop,loop[1:]):
                        connect(left,right)

    def round_caps(rim):
        for side, mode in enumerate(ends):
            if mode == "Open":
                continue
            if cap_layout[side]:
                density_disk(side, size, divisions, cap_layout[side], mode, rim, node, connect, patch, density)
                continue
            j = side * v
            height = z * (side - .5)
            center = node(("cap", j), (0, 0, height))
            if mode == "Nodes":
                continue
            if mode == "Radial":
                for i in range(u):
                    connect(center, rim(i, j))
                continue

            # A central fan avoids collapsed crossings at radius zero.
            # The outer annulus shares the body's actual seam and rim nodes.
            inner_radius = x/2*redistribute(density, "R", .5)

            def disk(i, level):
                i %= u
                if level == 1:
                    return rim(i, j)
                theta = angles[i]
                inner = node(("inner", i, j), (inner_radius*cos(theta), inner_radius*sin(theta), height))
                connect(center, inner)
                return inner
            patch(u, 1, disk, mode, flat=True)

    x, y, z = size
    u, v, w = divisions
    angles = 2*pi*redistribute(density, "theta", np.arange(u+1)/u)
    if shape == "Wrap":
        from . import weave_wrap
        cfg = weave_wrap.checked(wrap or {})
        params, sample = weave_wrap.sleeve(size, divisions, angles, density, profile, cfg, node, connect, patch,rings=rings,bands=bands)
        points = np.array([xyz for _, xyz in nodes.values()])
        spans = weave_wrap.paths(points, edges, [] if helical else crossings, lift, params, sample, adaptive=bool(rings))
        if helical:
            spans.update(helices(points, crossings, lift, params=params, surface=sample))
        return points, edges, spans
    if shape in SURFACES and rings:
        from .weave_wrap import paths
        grids={}
        for n in set(rings):
            theta=2*pi*redistribute(density,"theta",np.arange(n)/n)
            g,t=surface_grid(shape,size,n,v,density,profile,exponent,waist,theta)
            grids[n]=theta,g,t
        params={}
        def variable_surface(i,j):
            if shape=="Torus":
                j%=v
            n=rings[j]
            i%=n
            angle,grid,levels=grids[n]
            if ((shape in ("Capsule","Superellipsoid") and j in (0,v)) or (shape=="Cone" and j==v)):
                idx = node(("pole",j),(0.,0.,grid[0,j,2]))
                if helical:
                    params[idx] = (np.nan, j/v, 0., j/v)
                return idx
            idx=node((i,j),grid[i,j])
            params[idx]=(angle[i]/(2*pi),levels[i,j],i/n,j/v)
            return idx
        bands(rings,variable_surface)
        round_caps(variable_surface)
        points=np.array([xyz for _,xyz in nodes.values()])
        def sample(s,t):
            return surface_xyz(shape,size,2*pi*s,t,exponent,waist)
        if helical:
            spans = helices(points, crossings, lift, params=params, surface=sample, torus=shape=="Torus")
            fill_transitions(points, edges, spans, params, sample, torus=shape=="Torus")
        else:
            spans=paths(points,edges,crossings,lift,params,sample,adaptive=True,torus=shape=="Torus")
        spans.update(_woven_spans(points,flat_crossings,"Box",lift))
        return points,edges,spans
    if shape in SURFACES:
        if shape in ("Torus", "Capsule"):
            v = max(v, 4)
        grid, parameters = surface_grid(shape, size, u, v, density, profile, exponent, waist, angles)

        params = {}
        def surface(i, j):
            i %= u
            if shape == "Torus":
                j %= v
            if ((shape in ("Capsule", "Superellipsoid") and j in (0, v))
                    or (shape == "Cone" and j == v)):
                idx = node(("pole", j), (0., 0., grid[0, j, 2]))
                if helical:
                    params[idx] = (np.nan, j/v)
                return idx
            idx = node((i, j), grid[i, j])
            if helical:
                params[idx] = (angles[i]/(2*pi), parameters[i,j])
            return idx

        patch(u, v, surface)
        round_caps(surface)
    elif shape in ("Cube", "Box"):
        # Rings are sampled along Z and scaled from X divisions on both side pairs.
        if rings and (len(rings) != w + 1 or rings[0] != u or rings[-1] != u):
            raise ValueError("Box rings must span all Z layers and match both cap rims")
        lengths = (x, x, x) if shape == "Cube" else size
        for axis in range(3):
            first, second = (axis + 1) % 3, (axis + 2) % 3
            for end in (0, divisions[axis]):
                def face(i, j):
                    key = [0, 0, 0]
                    key[axis], key[first], key[second] = end, i, j
                    xyz = tuple((k / n - .5) * length for k, n, length in zip(key, divisions, lengths))
                    return node(tuple(key), xyz)
                mode = ends[int(end > 0)] if axis == 2 else pattern
                if axis < 2 and sides:
                    choice = sides[2*axis+int(end>0)]
                    mode = pattern if choice == "Auto" else choice
                if mode == "Open":
                    continue
                if axis<2 and rings:
                    other=1-axis
                    counts=[max(1,round(n*divisions[other]/u)) for n in rings]
                    def side_point(i,j):
                        key=[0,0,j]
                        key[axis]=end
                        key[other]=divisions[other]*i/counts[j]
                        xyz=tuple((k/n-.5)*length for k,n,length in zip(key,divisions,lengths))
                        return node(tuple(key),xyz)
                    bands(counts,side_point,mode)
                elif axis == 2 and cap_layout[int(end > 0)]:
                    side = int(end > 0)
                    rectangle(side, lengths, divisions, cap_layout[side], mode, face, node, connect, patch)
                else:
                    patch(divisions[first], divisions[second], face, mode)
    else:
        counts = rings or [u]*(v+1)
        circle = {n: 2*pi*redistribute(density,"theta",np.arange(n)/n) for n in set(counts)}

        def ring(i, j):
            i %= counts[j]
            radius, height = x / 2, z * (j / v - .5)
            if shape == "Sphere":
                if j in (0, v) and not polar[int(j>0)]:
                    return node(("pole", j), (0, 0, radius if j else -radius))
                angle = pi * ((polar[0]+(180-sum(polar))*j/v)/180-.5)
                radius, height = radius * cos(angle), radius * sin(angle)
            theta = circle[counts[j]][i]
            return node((i, j), (radius * cos(theta), radius * sin(theta), height))
        if volume:
            # Each radial layer shares its vertices with the transverse ties.
            # A single spine avoids duplicating coincident nodes at r = 0.
            def layer(i, j):
                i %= counts[j]
                theta = circle[counts[j]][i]
                return node((k, i, j), (radius*cos(theta), radius*sin(theta), z*(j/v-.5)))

            radii = x/2*redistribute(density, "R", np.arange(w+1)/w)
            for k in range(1, w+1):
                radius = radii[k]
                bands(counts,layer)
                if pattern == "Nodes":
                    continue
                for j in range(v+1):
                    center = node(("axis", j), (0, 0, z*(j/v-.5)))
                    if j:
                        connect(center, nodes["axis", j-1][0])
                    for i in range(counts[j]):
                        connect(layer(i, j), center if k == 1 else nodes[k-1, i, j][0])
        else:
            if wall:
                bands(counts,ring)
            round_caps(ring)
    if not nodes:
        return np.empty((0,3)), set(), {}
    points = np.array([xyz for _, xyz in nodes.values()])
    if density is not None and shape not in SURFACES:
        from .weave_density import distribute
        points = distribute(points, shape, profile, density, x/2 if shape=="Sphere" else z/2, polar)
    if helical and shape in SURFACES:
        def sample(s, t):
            return surface_xyz(shape, size, 2*pi*s, t, exponent, waist)
        spans = helices(points, crossings, lift, params=params, surface=sample, torus=shape=="Torus")
        fill_transitions(points, edges, spans, params, sample, torus=shape=="Torus")
    elif helical and shape in ("Cylinder", "Sphere"):
        spans = helices(points, crossings, lift, sphere=shape=="Sphere", radial_step=x/(2*w) if volume else None)
        if shape == "Sphere" or (rings and not volume):
            params = {}
            for key, (idx, _) in nodes.items():
                if key[0] == "pole":
                    params[idx] = (np.nan, np.sign(points[idx, 2])*pi/2)
                elif isinstance(key[0], (int, np.integer)):
                    px, py, pz = points[idx]
                    level = np.arctan2(pz, np.hypot(px, py)) if shape == "Sphere" else pz
                    params[idx] = (np.arctan2(py, px)/(2*pi), level)

            def round_surface(s, t):
                r = x/2*np.cos(t) if shape == "Sphere" else x/2
                h = x/2*np.sin(t) if shape == "Sphere" else t
                return np.stack((r*np.cos(2*pi*s), r*np.sin(2*pi*s), h), axis=-1)

            fill_transitions(points, edges, spans, params, round_surface)
    elif shape in SURFACES and crossings:
        spans = _surface_spans(points, crossings, crossing_cells, parameters, shape, size, exponent, waist, lift, angles)
    else:
        spans = _woven_spans(points, crossings, shape, lift, x/(2*w) if volume else None)
    if flat_crossings:
        spans.update(_woven_spans(points, flat_crossings, "Box", lift))
    return points, edges, spans


def _surface_spans(points, crossings, cells, parameters, shape, size, exponent, waist, lift, angles):
    """Follow each parametric patch, including the unwrapped final torus interval."""
    rows = np.asarray(crossings)
    i, j = np.asarray(cells).T
    u = len(parameters)
    right = (i+1) % u
    a, b = parameters[i, j], parameters[right, j]
    c, d = parameters[right, j+1], parameters[i, j+1]
    corners = points[rows[:, :4]]
    pitch = np.linalg.norm(np.roll(corners, 1, axis=1)-corners, axis=2).min(axis=1)
    t = np.linspace(0, 1, 13)[None, :]
    result = {}
    for start, end, f, sign in ((0, 2, t, 1), (1, 3, 1-t, -1)):
        angle = (1-f)*angles[i, None]+f*angles[i+1, None]
        left_t = (1-t)*a[:, None]+t*d[:, None]
        right_t = (1-t)*b[:, None]+t*c[:, None]
        level = (1-f)*left_t+f*right_t

        def sample(theta, h):
            return surface_xyz(shape, size, theta, h, exponent, waist)

        path = sample(angle, level)
        du = sample(angle+1e-5, level)-sample(angle-1e-5, level)
        dv = sample(angle, np.minimum(1, level+1e-5))-sample(angle, np.maximum(0, level-1e-5))
        normal = np.cross(du, dv)
        normal /= np.maximum(np.linalg.norm(normal, axis=2, keepdims=True), 1e-25)
        amplitude = sign*lift/100*pitch*rows[:, 4]
        path += normal * (amplitude[:, None]*np.sin(pi*t)**2)[:, :, None]
        path[:, 0], path[:, -1] = corners[:, start], corners[:, end]
        for (m, n), curve in zip(rows[:, [start, end]].tolist(), path):
            result[min(m, n), max(m, n)] = curve if m < n else curve[::-1]
    # Retain the same per-cell pair ordering as the original woven primitives.
    return {key: result[key] for a, b, c, d, _ in crossings
            for key in (tuple(sorted((a, c))), tuple(sorted((b, d))))}


def _woven_spans(points, crossings, shape, lift, radial_step=None):
    """Route each diagonal pair above and below its common surface centre."""
    if not crossings:
        return {}
    cells = np.array(crossings)
    corners = points[cells[:, :4]]
    center = corners.mean(axis=1)
    if shape in ("Sphere", "Cylinder"):
        radial = center.copy()
        if shape == "Cylinder":
            radial[:, 2] = 0
        normal = radial / np.maximum(np.linalg.norm(radial, axis=1, keepdims=True), 1e-20)
        radii = np.linalg.norm(corners[:, 0, :2], axis=1, keepdims=True) if shape == "Cylinder" else np.linalg.norm(points[0])
        center += normal * radii - radial
    else:
        normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 3] - corners[:, 0])
        normal /= np.maximum(1e-20, np.linalg.norm(normal, axis=1, keepdims=True))
        if shape in ("Cube", "Box"):
            normal *= np.sign((normal * center).sum(axis=1, keepdims=True))
    pitch = np.linalg.norm(np.roll(corners, 1, axis=1) - corners, axis=2).min(axis=1)
    if radial_step is not None:
        pitch = np.minimum(pitch, radial_step)
    lift = normal * (lift/100 * pitch * cells[:, 4])[:, None]
    spans = {}
    t = np.linspace(0, 1, 13)[None, :, None]
    for start, end, mid in ((0, 2, center + lift), (1, 3, center - lift)):
        a, b = corners[:, start, None], corners[:, end, None]
        samples = (1-t)*a + t*b + 4*t*(1-t)*(mid[:, None] - (a+b)/2)
        for (i, j), curve in zip(cells[:, [start, end]].tolist(), samples):
            spans[min(i, j), max(i, j)] = curve if i < j else curve[::-1]
    return spans


def spline(points, bow):
    """Interpolate ordered anchors with cubic Hermite spans and optional radial bow."""
    points = np.asarray(points, dtype=float)
    if bow:
        a, b = points[:-1], points[1:]
        tangent = b - a
        tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
        mid = (a + b) / 2
        normal = mid - (mid * tangent).sum(axis=1, keepdims=True) * tangent
        flat = np.linalg.norm(normal, axis=1) < 1e-9
        normal[flat] = np.cross(tangent[flat], np.eye(3)[np.abs(tangent[flat]).argmin(axis=1)])
        normal /= np.linalg.norm(normal, axis=1, keepdims=True)
        expanded = np.empty((2 * len(points) - 1, 3))
        expanded[::2], expanded[1::2] = points, mid + bow * normal
        points = expanded
    velocities = np.gradient(points, axis=0)
    t = np.arange(16)[None, :, None] / 16
    s = 1 - t
    spans = (s*s*(1+2*t)*points[:-1, None] + t*t*(1+2*s)*points[1:, None]
             + s*s*t*velocities[:-1, None] - s*t*t*velocities[1:, None])
    return np.vstack((spans.reshape(-1, 3), points[-1]))
