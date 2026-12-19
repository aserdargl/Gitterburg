"""CPU depth preview of the exported triangle geometry without a graphics context."""
import numpy as np

from services.task_cancellation import raise_if_task_cancelled


def solid_preview(model, camera, cancel=None, size=1100, *, patch_map=None, wireframe=False):
    """Rasterize the front surface, keeping the closest triangle at each pixel."""
    right, up, toward = camera
    points = model.vertices @ np.array([right, -up, toward]).T
    points -= (points.min(axis=0)+points.max(axis=0))/2
    points *= (.92*size/np.ptp(points[:, :2], axis=0).max())
    points[:, :2] += size/2
    depth = np.full(size*size, -np.inf, dtype=np.float32)
    if wireframe:
        coverage = np.zeros(size*size, dtype=np.float32)
    for first in range(0, len(model.faces), 4096):
        raise_if_task_cancelled(cancel)
        a, b, c = points[model.faces[first:first+4096]].transpose(1, 0, 2)
        u, v = b-a, c-a
        determinant = u[:, 0]*v[:, 1]-u[:, 1]*v[:, 0]
        if wireframe:
            # Barycentric weights times projected altitudes give edge distances in pixels.
            lengths = np.stack([np.hypot(edge[:, 0], edge[:, 1]) for edge in (v, u, v-u)])
            heights = -determinant / np.maximum(lengths, 1e-12)
        lo = np.ceil(np.minimum(np.minimum(a, b), c)[:, :2]).astype(int)
        hi = np.floor(np.maximum(np.maximum(a, b), c)[:, :2]).astype(int)
        width, height = (hi-lo+1).T
        count = np.where(determinant < -1e-10, width*height, 0)
        # Bound temporary arrays even on a long thin triangulation.
        ends = count.cumsum()
        for offset in range(0, int(ends[-1]), 150000):
            index = np.arange(offset, min(offset+150000, ends[-1]))
            tri = np.searchsorted(ends, index, side="right")
            local = index - (ends[tri]-count[tri])
            x = lo[tri, 0] + local % width[tri]
            y = lo[tri, 1] + local // width[tri]
            dx, dy = x-a[tri, 0], y-a[tri, 1]
            s = (dx*v[tri, 1]-dy*v[tri, 0])/determinant[tri]
            t = (dy*u[tri, 0]-dx*u[tri, 1])/determinant[tri]
            inside = (s >= -1e-7) & (t >= -1e-7) & (s+t <= 1.0000001)
            z = a[tri, 2] + s*u[tri, 2] + t*v[tri, 2]
            pixels = (y*size+x)[inside]
            values = z[inside].astype(depth.dtype)
            np.maximum.at(depth, pixels, values)
            if patch_map is not None or wireframe:
                visible = values == depth[pixels]
            if wireframe:
                h = heights[:, tri[inside][visible]]
                w1, w2 = s[inside][visible], t[inside][visible]
                distance = np.minimum.reduce((h[0]*w1, h[1]*w2, h[2]*(1-w1-w2)))
                coverage[pixels[visible]] = np.clip(.92-distance, 0, 1)
            if patch_map is not None:
                patch_map.flat[pixels[visible]] = model.face_attributes["patch"][first + tri[inside][visible]]
    depth = depth.reshape(size, size)
    mask = np.isfinite(depth)
    depth[~mask] = 0
    dy, dx = np.gradient(depth)
    norm = np.sqrt(dx*dx+dy*dy+1)
    light = np.clip((.38*dx+.55*dy+.74)/norm, 0, 1)
    gloss = np.clip((.2*dx+.3*dy+.93)/norm, 0, 1)**24
    shade = (.35+.65*light)*(.8+.2*depth/size)
    rgb = shade[:, :, None]*[92, 166, 219] + 80*gloss[:, :, None]
    if wireframe:
        alpha = .8 * coverage.reshape(size, size, 1)
        rgb = rgb * (1-alpha) + np.array([12, 41, 72]) * alpha
    rgb[~mask] = [248, 250, 252]
    return rgb.clip(0, 255).astype(np.uint8)
