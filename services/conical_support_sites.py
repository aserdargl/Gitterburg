"""Sample the intersection of the specimen and its lowest horizontal plane."""

import numpy as np


def contact_candidates(parts, bottom, tolerance, count, check_cancel, *, cap_ceiling=None):
    """Sample coplanar face interiors, or contacts along edges and vertices."""
    weights = []
    for part in parts():
        check_cancel()
        _, areas = _contact_faces(part, bottom, tolerance, cap_ceiling)
        weights.append(areas.sum())
    total = sum(weights)
    size = max(64, 4 * count)
    if total <= 0:
        if cap_ceiling is not None:
            return np.empty((0, 2))
        return _edge_and_point_contacts(parts, bottom, tolerance, size, check_cancel)

    rng = np.random.default_rng(0)
    allocation = rng.multinomial(size, np.asarray(weights) / total)
    candidates = []
    for part, size in zip(parts(), allocation):
        check_cancel()
        if not size:
            continue
        triangles, areas = _contact_faces(part, bottom, tolerance, cap_ceiling)
        ids = rng.choice(len(triangles), size=size, p=areas / areas.sum())
        points = triangles[ids]
        uv = rng.random((size, 2))
        reflected = uv.sum(axis=1) > 1
        uv[reflected] = 1 - uv[reflected]
        candidates.append(points[:, 0] + (points[:, 1] - points[:, 0]) * uv[:, :1]
                          + (points[:, 2] - points[:, 0]) * uv[:, 1:])
    return np.concatenate(candidates)


def spread_sites(candidates, count, check_cancel, minimum_spacing=0.):
    """Return indices, starting centrally and filling the largest gaps."""
    if not len(candidates):
        return np.empty(0, dtype=int), np.inf
    nearest_squared = np.full(len(candidates), np.inf)
    center_offsets = candidates - candidates.mean(axis=0)
    index = np.argmin(np.einsum("ij,ij->i", center_offsets, center_offsets))
    indices = [index]
    minimum_squared = np.inf
    threshold = minimum_spacing ** 2
    for selected in range(1, count):
        if selected % 64 == 0:
            check_cancel()
        offsets = candidates - candidates[index]
        np.minimum(nearest_squared, np.einsum("ij,ij->i", offsets, offsets), out=nearest_squared)
        index = np.argmax(nearest_squared)
        separation_squared = nearest_squared[index]
        if separation_squared <= threshold:
            break
        indices.append(index)
        minimum_squared = min(minimum_squared, separation_squared)
    return np.array(indices), float(np.sqrt(minimum_squared))


def _contact_faces(part, bottom, tolerance, cap_ceiling):
    heights = part.vertices[:, 2]
    on_section = np.abs(heights - bottom) <= tolerance if cap_ceiling is None else heights <= cap_ceiling
    faces = part.faces[on_section[part.faces].all(axis=1)]
    triangles = part.vertices[faces, :2].astype(np.float64, copy=False)
    first = triangles[:, 1] - triangles[:, 0]
    second = triangles[:, 2] - triangles[:, 0]
    areas = np.abs(first[:, 0] * second[:, 1] - first[:, 1] * second[:, 0])
    return triangles, areas


def _edge_and_point_contacts(parts, bottom, tolerance, size, check_cancel):
    edges, points = [], []
    for part in parts():
        check_cancel()
        on_plane = np.abs(part.vertices[:, 2] - bottom) <= tolerance
        points.append(part.vertices[on_plane, :2])
        contacts = on_plane[part.faces]
        has_edge = contacts.sum(axis=1) == 2
        edges.append(part.vertices[part.faces[has_edge][contacts[has_edge]], :2].reshape(-1, 2, 2))
    check_cancel()
    candidates = np.unique(np.concatenate(points).astype(np.float64), axis=0)
    segments = np.concatenate(edges).astype(np.float64)
    vectors = segments[:, 1] - segments[:, 0]
    lengths = np.linalg.norm(vectors, axis=1)
    total_length = lengths.sum()
    rng = np.random.default_rng(0)
    if len(candidates) > size:
        candidates = candidates[rng.choice(len(candidates), size=size, replace=False)]
    if total_length > 0:
        ids = rng.choice(len(segments), size=size, p=lengths / total_length)
        sampled = segments[ids, 0] + vectors[ids] * rng.random((size, 1))
        candidates = np.concatenate((candidates, sampled))
    return candidates
