"""Resolve actual pattern crossings, independently of the camera projection."""
from core.weave_units import MIN_SIZE_MM
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

MODES = ("Free", "Joined", "Contact", "Welded", "Selective")


def defaults():
    return dict(mode="Free", tolerance=0., diameter=3., show=False, issues=False, picks={})


def checked(values):
    if not isinstance(values, dict):
        raise ValueError
    data = defaults()
    data.update(values)
    if (data.keys() != defaults().keys() or data["mode"] not in MODES
            or any(type(data[k]) is not bool for k in ("show", "issues"))
            or not isinstance(data["picks"], dict)):
        raise ValueError
    for key, low in (("diameter", MIN_SIZE_MM), ("tolerance", 0)):
        if type(data[key]) not in (int, float) or not low <= data[key] <= 10000:
            raise ValueError
    for key, ids in data["picks"].items():
        if (not isinstance(key, str) or not isinstance(ids, list)
                or any(type(i) is not int or i < 0 for i in ids)):
            raise ValueError
    data["picks"] = dict(data["picks"])
    return data


def midpoint(path, adaptive=False):
    if len(path) == 2:
        return path.mean(axis=0)
    if len(path) == 13 or (adaptive and len(path) in (25, 49)):
        return path[len(path)//2]
    dist = np.r_[0., np.linalg.norm(np.diff(path, axis=0), axis=1).cumsum()]
    return np.array([np.interp(dist[-1]/2, dist, col) for col in path.T])


def shifted(path, target, adaptive=False):
    # Keep both anchors fixed and interpolate smoothly to the new crossing.
    line = np.linspace(*path, 13) if len(path) == 2 else path
    if len(line) == 13 or (adaptive and len(line) in (25, 49)):
        t = np.linspace(-1, 1, len(line))
        mid = len(line)//2
    else:
        d = np.r_[0., np.linalg.norm(np.diff(line, axis=0), axis=1).cumsum()]
        t = 2*d/d[-1]-1 if d[-1] else np.linspace(-1, 1, len(line))
        mid = int(np.searchsorted(t, 0))
        if t[mid] != 0:
            line = np.insert(line, mid, midpoint(line), axis=0)
            t = np.insert(t, mid, 0.)
    return line + (1-t*t)[:, None]*(target-line[mid]), mid


def crossings(points, edges, spans, pairs, mode, picks, spec, *, adaptive=False):
    edges = edges.copy()
    spans = spans.copy()
    extra, markers, parents = [], {}, {}
    lo, hi = points[:, 2].min(), points[:, 2].max()
    for index, pair in enumerate(pairs):
        if not all(edge in edges for edge in pair):
            continue
        lines = [spans[k] if k in spans else points[list(k)] for k in pair]
        a, b = (midpoint(line, adaptive) for line in lines)
        center = (a+b)/2
        joined = mode in ("Joined", "Welded") or (mode == "Selective" and index in picks)
        markers[index] = center, joined
        if joined:
            node = len(points)+len(extra)
            extra.append(center)
            for edge, line in zip(pair, lines):
                edges.remove(edge)
                spans.pop(edge, None)
                path, mid = shifted(line, center, adaptive)
                for tip, half in zip(edge, (path[:mid+1], path[:mid-1:-1])):
                    key = tip, node
                    edges.add(key)
                    spans[key] = half
                    parents[key] = edge
        elif mode == "Contact":
            normal = a-b
            if np.linalg.norm(normal) < 1e-9:
                normal = np.cross(lines[0][-1]-lines[0][0], lines[1][-1]-lines[1][0])
            normal /= max(np.linalg.norm(normal), 1e-12)
            scale = 1+(spec.top/100-1)*(center[2]-lo)/max(hi-lo, 1e-12)
            for edge, line, sign in zip(pair, lines, (1, -1)):
                spans[edge], _ = shifted(line, center+sign*normal*max(spec.axes)*scale, adaptive)
    nodes = np.vstack((points, extra)) if extra else points
    return nodes, edges, spans, markers, parents


def merge(nodes, edges, spans, tolerance):
    # Bound displacement to tolerance, even for long chains of close points.
    ids = np.arange(len(nodes))
    if not tolerance:
        return nodes, edges, spans, ids
    tree = cKDTree(nodes)
    for i, point in enumerate(nodes):
        if ids[i] == i:
            near = np.asarray(tree.query_ball_point(point, tolerance))
            keep = near[ids[near] == near]
            ids[keep] = i
    if np.array_equal(ids, np.arange(len(ids))):
        return nodes, edges, spans, ids
    lines, result = {}, set()
    for edge in sorted(edges):
        i, j = ids[list(edge)]
        if i == j:
            continue
        key = int(min(i, j)), int(max(i, j))
        if key in result:
            continue
        result.add(key)
        if edge in spans:
            path = spans[edge].copy()
            path[0], path[-1] = nodes[i], nodes[j]
            lines[key] = path if i < j else path[::-1]
    return nodes[ids], result, lines, ids


def inspect_graph(ids, edges, curves):
    paths = list(edges)
    for path in curves:
        paths.extend((ids[i], ids[j]) for i, j in zip(path, path[1:]) if ids[i] != ids[j])
    pairs = np.asarray(paths, dtype=int).reshape(-1, 2)
    degree = np.bincount(pairs.ravel(), minlength=len(ids))
    visible = ids == np.arange(len(ids))
    isolated = np.flatnonzero(visible & (degree == 0))
    tips = np.flatnonzero(degree == 1)
    matrix = coo_matrix((np.ones(len(pairs)), pairs.T), shape=(len(ids), len(ids)))
    _, labels = connected_components(matrix, directed=False)
    active = labels[degree > 0]
    count = len(np.unique(active))
    detached = np.flatnonzero((degree > 0) & (labels != np.bincount(active).argmax())) if count > 1 else []
    return isolated, tips, detached, count
