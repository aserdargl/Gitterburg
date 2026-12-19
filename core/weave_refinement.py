"""Conforming local refinement of the Weave parent surface during a pull."""
import numpy as np

from .weave_ffd import pull_surface


def _metrics(points, faces):
    tri = points[faces]
    edges = tri[:, [1, 2, 0]] - tri
    lengths2 = np.einsum("ijk,ijk->ij", edges, edges)
    area2 = np.linalg.norm(np.cross(edges[:, 0], edges[:, 1]), axis=1)
    return lengths2, area2


def _split(faces, mid, points):
    """Use identical edge midpoints on both incident faces, including patch seams."""
    counts = (mid >= 0).sum(axis=1)
    chunks, parents = [], []
    for count in range(4):
        ids = np.flatnonzero(counts == count)
        if not len(ids):
            continue
        f, m = faces[ids], mid[ids]
        if count == 0:
            chunks.append(f)
            parents.append(ids)
            continue
        # Rotate so AB is the only cut edge, or CA is the only uncut edge.
        if count in (1, 2):
            start = m.argmax(axis=1) if count == 1 else m.argmin(axis=1) + 1
            order = (start[:, None] + np.arange(3)) % 3
            f = np.take_along_axis(f, order, axis=1)
            m = np.take_along_axis(m, order, axis=1)
        a, b, c = f.T
        x, y, z = m.T
        if count == 1:
            parts = [(a, x, c), (x, b, c)]
        elif count == 2:
            # Pick the shorter diagonal of the remaining quadrilateral.
            ay = ((points[a] - points[y])**2).sum(axis=1)
            xc = ((points[x] - points[c])**2).sum(axis=1)
            u, v = np.where(ay <= xc, a, x), np.where(ay <= xc, y, c)
            # When XC is chosen the two triangles are AXC and XYC.
            parts = [(x, b, y), (a, x, v), (u, y, c)]
        else:
            parts = [(a, x, z), (x, b, y), (z, y, c), (x, y, z)]
        chunks.extend(np.column_stack(part) for part in parts)
        parents.extend([ids] * len(parts))
    return np.vstack(chunks), np.concatenate(parents)


def _undersampled(points, faces, stroke, target):
    # A small brush can hit the middle of a triangle without touching a vertex.
    # Limit closest-point queries to large triangles near the brush.
    from trimesh.triangles import closest_point

    radius = stroke[3]
    if target[:, 0].max() <= (.75*radius)**2:
        return []
    tri = points[faces]
    span = np.linalg.norm(tri[:, [1, 2, 0]] - tri, axis=2).max(axis=1)
    dist = np.linalg.norm(tri.mean(axis=1) - stroke[:3], axis=1)
    ids = np.flatnonzero((span > .75*radius) & (dist < span+radius)
                         & (np.linalg.norm(stroke[4:]) > .1*np.sqrt(target[:, 0])))
    if not len(ids):
        return ids
    centers = np.broadcast_to(stroke[:3], (len(ids), 3))
    nearest = closest_point(tri[ids], centers)
    return ids[np.linalg.norm(nearest - centers, axis=1) < radius]


def pull_mesh(mesh, stroke):
    """Keep original IDs and local sizing. Only add samples where the pull stretches the mesh."""
    import trimesh

    src = np.asarray(mesh.vertices)
    faces = np.asarray(mesh.faces)
    patch = mesh.face_attributes["patch"]
    target = mesh.face_attributes.get("pull_size")
    dst = pull_surface(src, [stroke])
    if target is None:
        lengths, area = _metrics(src, faces)
        target = np.column_stack((lengths.max(axis=1), area))
    # Marked-node grabs have support just below the nearest neighbour distance.
    distance = np.linalg.norm(src - stroke[:3], axis=1)
    nearest = np.partition(distance, 1)[:2]
    single = nearest[0] == 0 and np.isclose(stroke[3], nearest[1]*.999999, rtol=1e-10, atol=0)
    # Bound interactive work on extreme displacements. A marked node must
    # retain exactly its original incident triangles.
    for _ in range(0 if single else 6):
        lengths, area = _metrics(dst, faces)
        moved = np.any(src != dst, axis=1)[faces].any(axis=1)
        cut = (lengths > target[:, :1] * 1.25**2) & moved[:, None]
        wide = np.flatnonzero((area > target[:, 1]*1.4) & moved)
        cut[wide, lengths[wide].argmax(axis=1)] = True
        sparse = _undersampled(src, faces, stroke, target)
        if len(sparse):
            edges, _ = _metrics(src, faces[sparse])
            cut[sparse, edges.argmax(axis=1)] = True
        if not cut.any():
            break
        a, b = faces, faces[:, [1, 2, 0]]
        keys = np.minimum(a, b)*len(src) + np.maximum(a, b)
        selected = np.unique(keys[cut])
        if len(src) + len(selected) > 200000:
            break
        index = np.searchsorted(selected, keys)
        hit = selected[index.clip(max=len(selected)-1)] == keys
        mid = np.where(hit, len(src)+index, -1)
        i, j = np.divmod(selected, len(src))
        samples = (src[i]+src[j])*.5
        src = np.vstack((src, samples))
        dst = np.vstack((dst, pull_surface(samples, [stroke])))
        faces, parent = _split(faces, mid, dst)
        patch, target = patch[parent], target[parent]
    result = trimesh.Trimesh(dst, faces, process=False)
    result.face_attributes.update(patch=patch, pull_size=target)
    result.metadata["base_count"] = mesh.metadata.get("base_count", len(mesh.vertices))
    return result
