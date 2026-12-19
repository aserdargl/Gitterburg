"""Weave geometry exchange and conservative clearance diagnostics in millimetres."""

import json
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree


def export_graph(filename, nodes, pairs, lines, spec, design):
    """Export a sampled graph. Shared identifiers represent shared junctions only."""
    if len(lines) != len(pairs):
        raise ValueError("Mismatched strand and node lists")
    used = sorted({int(i) for pair in pairs for i in pair}) if pairs else list(range(len(nodes)))
    ids = {k: i + 1 for i, k in enumerate(used)}
    vertices = [nodes[i].tolist() for i in used]
    elements = []
    for pair, line in zip(pairs, lines):
        start = ids[int(pair[0])]
        anchors = {}
        offset = 1
        for i in pair[1:-1]:
            j = offset + int(np.argmin(np.linalg.norm(line[offset:-1] - nodes[i], axis=1)))
            anchors[j] = ids[int(i)]
            offset = j + 1
        for j, point in enumerate(line[1:-1], 1):
            end = anchors.get(j)
            if end is None:
                vertices.append(point.tolist())
                end = len(vertices)
            if start != end:
                elements.append([start, end])
            start = end
        elements.append([start, ids[int(pair[-1])]])
    data = {
        "schema": "Gitterburg.Weave/1",
        "units": "mm",
        "index_base": 1,
        "nodes": vertices,
        "elements": elements,
        "section": vars(spec),
        "design": design,
    }
    Path(filename).write_text(json.dumps(data, allow_nan=False), encoding="utf-8")
    return data


def clearance(paths, width, gap):
    """Segment distance between non-incident paths using a bounding-sphere broad phase."""
    if len(paths) < 2:
        return 0, 0
    mid, radii, owner, starts, vectors = [], [], [], [], []
    endpoints = [{tuple(p[0]), tuple(p[-1])} for p in paths]
    for i, path in enumerate(paths):
        for a, b in zip(path, path[1:]):
            if np.linalg.norm(b - a) < 1e-10:
                continue
            mid.append((a + b) / 2)
            radii.append(np.linalg.norm(b - a) / 2)
            starts.append(a)
            vectors.append(b - a)
            owner.append(i)
    if not mid:
        return 0, 0
    tree = cKDTree(mid)
    cutoff = width + gap
    largest = max(radii)
    distances = {}
    for i, m in enumerate(mid):
        for j in tree.query_ball_point(m, radii[i] + largest + cutoff):
            if j <= i or owner[i] == owner[j] or endpoints[owner[i]] & endpoints[owner[j]]:
                continue
            if np.linalg.norm(m - mid[j]) > radii[i] + radii[j] + cutoff:
                continue
            u, v, w = vectors[i], vectors[j], starts[i] - starts[j]
            a, b, c, d, e = u @ u, u @ v, v @ v, u @ w, v @ w
            det = a * c - b * b
            s = min(1.0, max(0.0, (b * e - c * d) / det)) if det > 1e-12 * a * c else 0.0
            t = min(1.0, max(0.0, (b * s + e) / c))
            s = min(1.0, max(0.0, (b * t - d) / a))
            dist = np.linalg.norm(w + s * u - t * v)
            key = owner[i], owner[j]
            distances[key] = min(distances.get(key, cutoff), dist)
    return sum(d < width for d in distances.values()), sum(d < cutoff for d in distances.values())
