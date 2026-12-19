"""Planar construction curves in the nominal Weave coordinate system."""
import numpy as np

PLANES = ("XZ", "YZ", "XY")
MODES = ("reference", "align", "top", "bottom", "follow")


KINDS = ("Polyline", "Spline", "Line", "Circle", "Ellipse", "Square", "Rectangle", "Polygon")
TWO_POINT = {"Line", "Circle", "Ellipse", "Square", "Rectangle"}
CLOSED = {"Circle", "Ellipse", "Square", "Rectangle", "Polygon"}


def checked_shape(data):
    kind, pts = data.get("kind", "Polyline"), data.get("points", [])
    if kind not in KINDS or not isinstance(pts, list) or (kind in TWO_POINT and len(pts) > 2):
        raise ValueError
    if any(not isinstance(p, (tuple, list)) or len(p) != 2 or
           any(type(v) not in (float, int) or not np.isfinite(v) for v in p) for p in pts):
        raise ValueError
    return dict(kind=kind, points=[list(p) for p in pts])


def outline(kind, points):
    """Sample the same curve for display and modeling. Keep editable handles separate."""
    p = np.asarray(points, dtype=float).reshape(-1, 2)
    if len(p) < 2:
        return p
    if kind == "Spline" and len(p) >= 3:
        from scipy.interpolate import PchipInterpolator
        p = p[np.r_[True, np.linalg.norm(np.diff(p, axis=0), axis=1) > 1e-9]]
        if len(p) < 3:
            return p
        t = np.r_[0., np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
        samples = np.linspace(t[:-1], t[1:], 16, endpoint=False, axis=1).ravel()
        return PchipInterpolator(t, p)(np.r_[samples, t[-1]])
    if kind == "Polygon" and len(p) > 2:
        return np.vstack((p, p[0]))
    if kind in ("Circle", "Ellipse"):
        radii = abs(p[1]-p[0])
        if kind == "Circle":
            radii[:] = np.linalg.norm(radii)
        theta = np.linspace(0, 2*np.pi, 129)
        curve = p[0] + np.column_stack((np.cos(theta), np.sin(theta))) * radii
        curve[-1] = curve[0]
        return curve
    if kind in ("Square", "Rectangle"):
        x, y = p[0]
        dx, dy = p[1]-p[0]
        if kind == "Square":
            side = max(abs(dx), abs(dy))
            dx, dy = np.copysign(side, [dx, dy])
        return np.array([[x,y], [x+dx,y], [x+dx,y+dy], [x,y+dy], [x,y]])
    return p


def checked_sketch(data):
    plane = data.get("plane", "XZ")
    mode = data.get("mode", "reference")
    others = data.get("others", [])
    index = data.get("index", 0)
    if (plane not in PLANES or mode not in MODES or not isinstance(others, list)
            or type(index) is not int or not 0 <= index <= len(others)):
        raise ValueError
    return dict(plane=plane, mode=mode, index=index, others=[checked_shape(row) for row in others],
                **checked_shape(data))


def axes(data):
    return tuple("XYZ".index(k) for k in data["plane"])


def guide(data, size):
    """Return an immutable transform and a diagnostic for incomplete drawings."""
    mode = data["mode"]
    pts = data["points"]
    if mode == "reference":
        return None, None
    if len(pts) < (1 if mode == "align" else 2):
        return None, "points"
    a, b = axes(data)
    h = size[b] / 2
    kind = data.get("kind", "Polyline")
    curve = outline(kind, pts)
    if kind in CLOSED:
        if len(pts) < (3 if kind == "Polygon" else 2) or np.any(np.ptp(curve, axis=0) < 1e-9):
            return None, "points"
        if mode == "align":
            center = (curve.min(axis=0) + curve.max(axis=0)) / 2
            return (mode, a, b, h, (*center, 0., 1.)), None
        if mode == "follow" or kind == "Polygon":
            return None, "open"
        if kind in ("Circle", "Ellipse"):
            curve = curve[:65] if mode == "top" else curve[64:]
        else:
            y = curve[:, 1].max() if mode == "top" else curve[:, 1].min()
            curve = curve[curve[:, 1] == y][:2]
    if mode == "align":
        direction = np.subtract(pts[1], pts[0]) if len(pts) > 1 else np.array([0., 1.])
        length = np.linalg.norm(direction)
        if length < 1e-9:
            return None, "points"
        return (mode, a, b, h, (*pts[0], *(direction/length))), None
    if len(curve) < 2:
        return None, "points"
    x, y = curve.T
    key, value = (y, x) if mode == "follow" else (x, y)
    if key[-1] < key[0]:
        key, value = key[::-1], value[::-1]
    if np.any(np.diff(key) <= 1e-9):
        return None, "vertical" if mode == "follow" else "horizontal"
    if mode != "follow":
        if key[0] > -size[a]/2 or key[-1] < size[a]/2:
            return None, "width"
        if (mode == "top" and min(value) <= -h) or (mode == "bottom" and max(value) >= h):
            return None, "invert"
    return (mode, a, b, h, (tuple(key), tuple(value))), None


def transform(points, spec):
    if spec is None:
        return points
    mode, a, b, h, values = spec
    result = np.array(points, dtype=float, copy=True)
    if mode == "align":
        x, y, sine, cosine = values
        result[..., a] = x + cosine*points[..., a] + sine*points[..., b]
        result[..., b] = y - sine*points[..., a] + cosine*points[..., b]
        return result
    key, value = values
    t = (points[..., b] + h) / (2*h)
    if mode == "follow":
        height = key[0] + t * (key[-1] - key[0])
        result[..., b] = height
        result[..., a] += np.interp(height, key, value)
    else:
        target = np.interp(points[..., a], key, value)
        result[..., b] = (-h + t*(target+h) if mode == "top" else target + t*(h-target))
    return result


def transform_path(path, spec):
    """Split segments at sketch vertices so sparse grids retain sharp turns."""
    if spec is None or spec[0] == "align":
        return transform(path, spec)
    mode, a, b, h, (key, _) = spec
    if len(key) == 2:
        return transform(path, spec)
    cuts = np.array(key[1:-1])
    if mode == "follow":
        cuts = 2*h*(cuts-key[0])/(key[-1]-key[0])-h
    coord = path[:, b if mode == "follow" else a]
    parts = []
    for i, (start, end) in enumerate(zip(coord, coord[1:])):
        parts.append(path[i])
        if abs(end-start) > 1e-10:
            t = (cuts-start)/(end-start)
            for f in sorted(t[(t > 1e-9) & (t < 1-1e-9)]):
                parts.append(path[i] + f*(path[i+1]-path[i]))
    return transform(np.array([*parts, path[-1]]), spec)
