"""Redistribute fixed-count Weave coordinates by integrated relative density."""
from copy import deepcopy
from math import isfinite

import numpy as np

from .weave_shape import deform, METHODS, interpolate_rows

MODES = ("Uniform", "Arc length", "Adaptive")
MAX_BANDS = 16
# Bottom and top (%), relative weights, sector centre and angular width, enabled.
DEFAULT_BAND = [30, 60, 2, 2, 0, 360, True]


PERIODIC = ("theta", "tube")
AXES = ("X", "Y", "Z", "R", "theta", "latitude", "tube")


def density_axes(shape):
    if shape in ("Cube", "Box"):
        return ("Z", "X", "Y")
    if shape in ("Sphere", "Superellipsoid"):
        return ("latitude", "theta", "Z")
    if shape == "Torus":
        return ("tube", "theta", "Z")
    if shape == "Capsule":
        return ("Z", "theta")
    return ("Z", "theta", "R")


def default_curve():
    return {"method": "PCHIP", "rows": [[0, 1.], [50, 1.], [100, 1.]], "enabled": True}


def checked_curve(axis, curve):
    rows = curve["rows"]
    if (axis not in AXES or curve["method"] not in METHODS or type(curve["enabled"]) is not bool
            or not isinstance(rows, list) or not 2 <= len(rows) <= 101):
        raise ValueError
    last = -1
    for row in rows:
        if (not isinstance(row, list) or len(row) != 2
                or any(type(v) not in (int, float) or not isfinite(v) for v in row)
                or not last+1-1e-9 <= row[0] <= 100 or not .1 <= row[1] <= 10):
            raise ValueError
        last = row[0]
    if rows[0][0] != 0 or last != 100 or (axis in PERIODIC and rows[0][1] != rows[-1][1]):
        raise ValueError


def curve_values(curve, axis, positions):
    """Use the same bounded spline for the plot and integration samples."""
    rows, method = curve["rows"], curve["method"]
    if axis in PERIODIC and method != "Linear":
        # Copy neighboring periods so PCHIP has matching slopes at the seam.
        from scipy.interpolate import CubicSpline, make_interp_spline
        h, v = np.asarray(rows, float).T
        if len(h) == 2:
            return np.full_like(positions, v[0], dtype=float)
        if method == "PCHIP":
            rows = [[h[-2]-100, v[-2]], *rows, [100+h[1], v[1]]]
        else:
            factory = CubicSpline if method == "Cubic spline" else make_interp_spline
            return factory(h, v, bc_type="periodic")(positions).clip(.1, 10)
    return interpolate_rows(rows, method, positions)[..., 0].clip(.1, 10)


def active_curve(density, axis):
    curve = (density or {}).get("curves", {}).get(axis)
    if curve and curve["enabled"] and any(v != curve["rows"][0][1] for _, v in curve["rows"]):
        return curve


def redistribute(density, axis, fractions):
    """Invert cumulative relative density, preserving endpoints and sample count."""
    curve = active_curve(density, axis)
    if not curve:
        return fractions
    t = np.linspace(0, 1, 2049)
    mass = curve_values(curve, axis, 50*(t[1:]+t[:-1]))
    cdf = np.r_[0., mass.cumsum()]
    return np.interp(fractions*cdf[-1], cdf, t)


def axial_mass(density, shape, h, t):
    mass = np.ones_like(h)
    for axis in density_axes(shape):
        if axis not in ("Z", "latitude", "tube"):
            continue
        curve = active_curve(density, axis)
        if curve:
            mass *= curve_values(curve, axis, h if axis == "Z" else 50*(t[1:]+t[:-1]))
    return mass


def default_density():
    return {"mode": MODES[0], "bands": []}


def checked_density(data):
    bands = data["bands"]
    if data["mode"] not in MODES or not isinstance(bands, list) or len(bands) > MAX_BANDS:
        raise ValueError
    for band in bands:
        if not isinstance(band, list) or len(band) != 7 or type(band[-1]) is not bool:
            raise ValueError
        if any(type(v) not in (float, int) or not isfinite(v) for v in band[:-1]):
            raise ValueError
        bottom, top, low, high, angle, width, _ = band
        if not (0 <= bottom <= top-1 <= 99 and .1 <= low <= 10 and .1 <= high <= 10
                and 0 <= angle <= 360 and 1 <= width <= 360):
            raise ValueError
    curves = data.get("curves", {})
    if not isinstance(curves, dict):
        raise ValueError
    for axis, curve in curves.items():
        checked_curve(axis, curve)
    return deepcopy(data)


def weights(heights, angle, bands):
    """Multiply overlapping ramps, feathering the outer quarter of each sector."""
    result = np.ones_like(heights, dtype=float)
    for start, end, low, high, center, width, enabled in bands:
        if not enabled:
            continue
        distance = abs((angle-center+180) % 360-180)
        coverage = 1 if width == 360 else min(1, max(0, 4-8*distance/width))
        if coverage:
            inside = (heights >= start) & (heights < end)
            ramp = low + (high-low)*(heights[inside]-start)/(end-start)
            result[inside] *= 1 + coverage*(ramp-1)
    return result.clip(.05, 20)


def surface_metric(points, shape, profile, mode, t):
    """Estimate mean deformed meridian length and turning over eight directions."""
    if mode == "Uniform":
        return np.ones(len(t)-1)
    radius = np.abs(points).max(axis=0)
    azimuth = np.arange(8)*np.pi/4
    xy = np.stack([np.cos(azimuth), np.sin(azimuth)], axis=1)
    if shape in ("Cube", "Box"):
        xy = xy / np.abs(xy).max(axis=1, keepdims=True) * radius[:2]
    else:
        xy *= np.linalg.norm(points[:, :2], axis=1).max() if shape == "Cylinder" else radius[2]
    paths = np.empty((8, len(t), 3))
    paths[:, :, :2] = xy[:, None, :]
    paths[:, :, 2] = radius[2]*(2*t-1)
    if shape == "Sphere":
        paths[:, :, :2] *= np.sin(np.pi*t)[None, :, None]
        paths[:, :, 2] = -radius[2]*np.cos(np.pi*t)
    return meridian_metric(paths, 2*radius[2], profile, mode)


def meridian_metric(paths, height, profile, mode):
    if mode == "Uniform":
        return np.ones(paths.shape[1]-1)
    if profile and "metric_frame" in profile:
        order,height = profile["metric_frame"]
        paths = paths[:,:,order]
    world = deform(paths.reshape(-1, 3), height, profile).reshape(paths.shape) if profile else paths
    steps = np.diff(world, axis=1)
    lengths = np.linalg.norm(steps, axis=2).clip(min=1e-12)
    metric = lengths.mean(axis=0)
    if mode == "Adaptive":
        tangent = steps/lengths[:, :, None]
        turn = np.linalg.norm(np.gradient(tangent, axis=1), axis=2).mean(axis=0)
        metric += turn*metric.sum()/(2*np.pi)
    return metric


def distribute(points, shape, profile, density, radius=None, polar=(0,0)):
    """Keep indices, seam closure, caps and poles fixed while moving interior rows."""
    bands = density["bands"]
    mode = density["mode"]
    if shape in ("Cube", "Box"):
        points = points.copy()
        for i, axis in enumerate(("X", "Y")):
            if active_curve(density, axis):
                half_width = np.abs(points[:, i]).max()
                if not half_width:
                    continue
                fraction = .5 + points[:, i]/(2*half_width)
                points[:, i] = (redistribute(density, axis, fraction)-.5)*2*half_width
    if (mode == "Uniform" and not any(b[-1] for b in bands) and not active_curve(density, "Z")
            and not (shape == "Sphere" and active_curve(density, "latitude"))):
        return points
    if not np.ptp(points[:,2]):
        return points
    t = np.linspace(0, 1, 1025)
    sphere = shape == "Sphere"
    z = -np.cos(np.pi*t) if sphere else 2*t-1
    h = 50+25*(z[1:]+z[:-1])
    metric = surface_metric(points, shape, profile, mode, t)
    metric *= axial_mass(density, shape, h, t)
    half = radius if shape in ("Cylinder","Sphere") and radius else points[:, 2].max()
    out = points.copy()
    if sphere and any(polar):
        t = np.linspace(polar[0]/180, 1-polar[1]/180, 1025)
        metric = np.interp((t[1:]+t[:-1])/2, (np.arange(1024)+.5)/1024, metric)
        h = 50-25*(np.cos(np.pi*t[1:])+np.cos(np.pi*t[:-1]))
        interior = np.flatnonzero((points[:,2]>points[:,2].min()) & (points[:,2]<points[:,2].max()))
    else:
        interior = np.flatnonzero(np.abs(points[:, 2]) < half)
    angles = np.degrees(np.arctan2(points[interior, 1], points[interior, 0])).round(8)
    if all(not b[-1] or b[5] == 360 for b in bands):
        angles.fill(0)
    for angle in np.unique(angles):
        ids = interior[angles == angle]
        mass = metric*weights(h, angle, bands)
        cumulative = np.r_[0., mass.cumsum()]
        old = points[ids, 2]/half
        fraction = np.arccos(-old)/np.pi if sphere else (old+1)/2
        new = np.interp((fraction-t[0])/(t[-1]-t[0])*cumulative[-1], cumulative, t)
        if sphere:
            out[ids, :2] *= (np.sin(np.pi*new)/np.sin(np.pi*fraction))[:, None]
            out[ids, 2] = -half*np.cos(np.pi*new)
        else:
            out[ids, 2] = half*(2*new-1)
    return out
