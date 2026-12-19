"""Section profiles and ordered deformations in the undeformed Z coordinate."""
from copy import deepcopy
from math import isfinite

import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator, make_interp_spline

METHODS = ("Linear", "PCHIP", "Cubic spline", "B-spline")
# minimum, maximum, initial value, unit
LIMITS = {
    "Twist": (-720, 720, 45, "deg"),
    "Bend": (-180, 180, 30, "deg"),
    "Taper": (-95, 300, -30, "%"),
    "Bulge": (0, 300, 30, "%"),
    "Pinch": (0, 95, 30, "%"),
    "Wave": (-1000, 1000, 5, "mm"),
}


def default_axis():
    return [[0, 0, 0], [50, 0, 0], [100, 0, 0]]


def axis_spline(profile):
    rows = np.asarray(profile.get("axis", default_axis()), dtype=float)
    return CubicSpline(rows[:, 0], rows[:, 1:], bc_type="natural")


def axis_active(profile):
    return any(x or y for _, x, y in profile.get("axis", ()))


def sweep(p, height, h, profile):
    """Rotate each transverse section from +Z to the spline tangent without axial spin."""
    curve = axis_spline(profile)
    slope = curve(h, 1) * (100 / height)
    tangent = np.column_stack((slope, np.ones(len(p))))
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    normal = tangent[:, :2]
    dot = (p[:, :2]*normal).sum(axis=1)
    z = height*(h/100-.5)
    excess = p[:, 2]-z
    p[:, :2] += curve(h) + normal*(excess-dot/(1+tangent[:, 2]))[:, None]
    p[:, 2] = z - dot + excess*tangent[:, 2]


def default_profile():
    return {"axis": default_axis(), "method": "PCHIP", "sections": [[0, 100, 100, 0], [100, 100, 100, 0]], "stack": []}


def checked_profile(data):
    def number(x, low, high):
        return type(x) in (float, int) and isfinite(x) and low <= x <= high

    rows = data["sections"]
    if (data["method"] not in METHODS or not isinstance(rows, list) or not 2 <= len(rows) <= 101
            or rows[0][0] != 0 or rows[-1][0] != 100 or not isinstance(data["stack"], list)
            or len(data["stack"]) > 24):
        raise ValueError
    last = -1
    for h, x, y, angle in rows:
        if not (number(h, last+1, 100) and number(x, 1, 400) and number(y, 1, 400)
                and number(angle, -720, 720)):
            raise ValueError
        last = h
    for kind, amount, start, end, enabled in data["stack"]:
        if not (number(amount, *LIMITS[kind][:2]) and number(start, 0, 99)
                and number(end, start+1, 100) and isinstance(enabled, bool)):
            raise ValueError
    options = data.get("editing", {})
    if not isinstance(options, dict) or any(type(v) is not bool for v in options.values()):
        raise ValueError
    if options.get("symmetric") and any(abs(a[0]+b[0]-100) > 1e-8 or a[1:] != b[1:]
                                         for a, b in zip(rows, reversed(rows))):
        raise ValueError
    result = deepcopy(data)
    axis = result.setdefault("axis", default_axis())
    if not isinstance(axis, list) or not 2 <= len(axis) <= 101:
        raise ValueError
    last = -1
    for row in axis:
        h, x, y = row
        if not (isinstance(row, list) and number(h, last+1, 100)
                and number(x, -10000, 10000) and number(y, -10000, 10000)):
            raise ValueError
        last = h
    if axis[0][0] != 0 or axis[-1][0] != 100:
        raise ValueError
    return result


def interpolate_rows(rows, method, heights):
    rows = np.asarray(rows, float)
    h, values = rows[:, 0], rows[:, 1:]
    if method == "Linear":
        out = np.stack([np.interp(heights, h, col) for col in values.T], axis=-1)
    elif method == "B-spline":
        out = make_interp_spline(h, values, k=min(3, len(h)-1))(heights)
    else:
        interpolator = (PchipInterpolator(h, values) if method == "PCHIP"
                        else CubicSpline(h, values, bc_type="natural"))
        out = interpolator(heights)
    return out


def evaluate(profile, heights):
    out = interpolate_rows(profile["sections"], profile["method"], heights)
    out[..., :2] = out[..., :2].clip(1, 400)
    out[..., 2] = out[..., 2].clip(-720, 720)
    return out


def rotate(points, angle):
    c, s = np.cos(angle), np.sin(angle)
    x, y = points[:, 0], points[:, 1]
    points[:, 0], points[:, 1] = c*x - s*y, s*x + c*y


def deform(points, height, profile):
    """Apply the same material-coordinate map to anchors and strand interiors."""
    p = np.array(points, dtype=float, copy=True)
    h = (50 + 100 * p[:, 2] / height).clip(0, 100)
    params = evaluate(profile, h)
    p[:, :2] *= params[:, :2] / 100
    rotate(p, np.deg2rad(params[:, 2]))
    if axis_active(profile):
        sweep(p, height, h, profile)
    return apply_modifiers(p, height, h, profile)


def apply_modifiers(p, height, h, profile):
    for kind, amount, start, end, enabled in profile["stack"]:
        if not enabled or not amount:
            continue
        t = ((h-start)/(end-start)).clip(0, 1)
        if kind == "Twist":
            rotate(p, np.deg2rad(amount)*t)
        elif kind == "Bend":
            # Constant-curvature arc, with a tangent extension after the bend.
            angle = np.deg2rad(amount)
            length = height*(end-start)/100
            origin = height*(start/100-.5)
            c, s = np.cos(angle*t), np.sin(angle*t)
            tail = p[:, 2] - origin - length*t
            x = p[:, 0].copy()
            p[:, 0] = x*c + 2*np.sin(angle*t/2)**2*length/angle + tail*s
            p[:, 2] = origin + (length/angle-x)*s + tail*c
        elif kind == "Wave":
            p[:, 0] += amount*np.sin(2*np.pi*t)
        else:
            strength = t if kind == "Taper" else np.sin(np.pi*t)**2
            sign = -1 if kind == "Pinch" else 1
            p[:, :2] *= (1 + sign*amount*strength/100)[:, None]
    return p


def deform_strands(samples, height, profile):
    """Split segments at section planes, including narrow local effects between rings."""
    levels = [row[0] for row in profile["sections"]]
    if axis_active(profile):
        axis = profile["axis"]
        for a, b in zip(axis, axis[1:]):
            levels.extend(np.linspace(a[0], b[0], 9))
    for kind, amount, start, end, enabled in profile["stack"]:
        if enabled:
            levels.extend(np.linspace(start, end, 17 if kind in ("Wave", "Twist") else 9))
    planes = (np.unique(levels)/100-.5)*height
    width = samples.shape[1]
    points = samples.reshape(-1, 3)
    z = points[:, 2]
    low = np.searchsorted(planes, np.minimum(z[:-1], z[1:]), side="right")
    high = np.searchsorted(planes, np.maximum(z[:-1], z[1:]), side="left")
    extra = np.maximum(0, high-low)
    extra[width-1::width] = 0  # never interpolate between distinct paths
    offsets = np.arange(len(points)) + np.r_[0, extra.cumsum()]
    refined = np.empty((offsets[-1]+1, 3))
    refined[offsets] = points
    segment = np.repeat(np.arange(len(extra)), extra)
    if len(segment):
        # Each gap receives its planes in the direction of the strand.
        order = np.arange(len(segment)) - np.repeat(extra.cumsum()-extra, extra)
        index = np.where(z[segment+1] > z[segment], low[segment]+order, high[segment]-1-order)
        t = (planes[index]-z[segment]) / (z[segment+1]-z[segment])
        refined[offsets[segment]+1+order] = points[segment] + t[:, None]*(points[segment+1]-points[segment])
    result = deform(refined, height, profile)
    return np.split(result, offsets[width::width])


def shape_network(nodes, edges, woven, height, profile):
    if (not axis_active(profile) and all(row[1:] == [100, 100, 0] for row in profile["sections"])
            and not any(item[-1] for item in profile["stack"])):
        return nodes, woven
    if not edges:
        return deform(nodes, height, profile), {}
    batches = {}
    for key in edges:
        batches.setdefault(len(woven[key]) if key in woven else 13, []).append(key)
    paths = {}
    for width, keys in batches.items():
        samples = np.linspace(nodes[[i for i, _ in keys]], nodes[[j for _, j in keys]], width, axis=1)
        for idx, key in enumerate(keys):
            if key in woven:
                samples[idx] = woven[key]
        paths.update(zip(keys, deform_strands(samples, height, profile)))
    return deform(nodes, height, profile), paths
