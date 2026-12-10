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


def elongated_patch_contacts(triangles, areas, center, spacing, max_sites):
    """Sample across a narrow patch at regular distances from its center support."""
    offsets = triangles.astype(np.float64) - center
    xy = offsets[..., :2]
    means = xy.mean(axis=1)
    centered_means = means - np.average(means, axis=0, weights=areas)
    # Integrate over each triangle so the axis does not depend on mesh density.
    centered = xy - means[:, None, :]
    covariance = (np.einsum("i,ij,ik->jk", areas, centered_means, centered_means)
                  + np.einsum("i,ivj,ivk->jk", areas, centered, centered) / 12)
    _, axes = np.linalg.eigh(covariance)
    transverse, longitudinal = axes.T
    along = xy @ longitudinal
    across = xy @ transverse
    low, high = along.min(), along.max()
    length = high - low
    if length < 3 * np.ptp(across):
        return

    spacing = max(spacing, length / max_sites)
    # Keep end contacts at least half a step inside the patch.
    first = int(np.ceil(low / spacing + 0.5))
    last = int(np.floor(high / spacing - 0.5))
    if first >= 0 and last <= 0:
        return

    coordinates = np.stack((along, across, offsets[..., 2]), axis=2)
    ordered = np.take_along_axis(coordinates, np.argsort(along, axis=1)[..., None], axis=1)
    start, middle, end = ordered.transpose(1, 0, 2)
    for step in range(first, last + 1):
        if step == 0:
            continue
        station = step * spacing
        in_slice = (start[:, 0] <= station) & (station <= end[:, 0]) & (start[:, 0] < end[:, 0])
        if not in_slice.any():
            continue
        a, b, c = start[in_slice], middle[in_slice], end[in_slice]
        on_left = (station < b[:, 0]) | (b[:, 0] == c[:, 0])
        short_start = np.where(on_left[:, None], a, b)
        short_end = np.where(on_left[:, None], b, c)
        edge_start = np.stack((a, short_start))
        edge_end = np.stack((c, short_end))
        fraction = (station - edge_start[..., 0]) / (edge_end[..., 0] - edge_start[..., 0])
        ends = edge_start[..., 1:] + fraction[..., None] * (edge_end[..., 1:] - edge_start[..., 1:])
        across_contact, z = _section_midpoint(ends)
        point = center.copy()
        point[:2] += longitudinal * station + transverse * across_contact
        point[2] += z
        yield point


def _section_midpoint(ends):
    """Find the midpoint of the material interval closest to the patch axis."""
    left = ends[..., 0].min(axis=0)
    right = ends[..., 0].max(axis=0)
    intervals = []
    for index in np.argsort(left):
        if intervals and left[index] <= intervals[-1][1] + 1e-7:
            intervals[-1][1] = max(intervals[-1][1], right[index])
        else:
            intervals.append([left[index], right[index]])
    low, high = min(intervals, key=lambda interval: max(interval[0], -interval[1], 0))
    midpoint = (low + high) / 2
    # Shared edges can differ by rounding. Snap a midpoint in that gap to material.
    nearest = np.clip(midpoint, left, right)
    midpoint = nearest[np.abs(nearest - midpoint).argmin()]
    covered = (left <= midpoint) & (right >= midpoint)
    a, b = ends[:, covered]
    width = b[:, 0] - a[:, 0]
    fraction = np.divide(midpoint - a[:, 0], width, out=np.zeros_like(width), where=width != 0)
    heights = a[:, 1] + np.clip(fraction, 0, 1) * (b[:, 1] - a[:, 1])
    heights[width == 0] = np.minimum(a[width == 0, 1], b[width == 0, 1])
    return midpoint, heights.min()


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
