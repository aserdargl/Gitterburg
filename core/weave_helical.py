"""Paired surface helices with a shared crossing and a variable angular rate."""
import numpy as np


def _progress(sample, uv):
    # Equalize circumferential travel per meridian length. Narrow sections turn
    # faster. Normalize each half independently to keep both wires at the centre.
    t = np.linspace(0., 1., 13)[None, :, None]
    left = uv[:, 0, None]*(1-t) + uv[:, 3, None]*t
    right = uv[:, 1, None]*(1-t) + uv[:, 2, None]*t
    mid = (left+right)/2
    delta = (right-left)*.001
    width = np.linalg.norm(sample(mid+delta)-sample(mid-delta), axis=-1)
    travel = np.linalg.norm(np.diff(sample(mid), axis=1), axis=-1)
    rate = travel / np.maximum(width[:, 1:]+width[:, :-1], 1e-12)
    # Avoid singular pitch near a pole or a sharp scan edge.
    mean = np.maximum(rate.mean(axis=1, keepdims=True), 1e-12)
    rate = np.clip(rate/mean, .25, 4).reshape(-1, 2, 6)
    fraction = rate.cumsum(axis=2)/rate.sum(axis=2, keepdims=True)
    return np.column_stack((np.zeros(len(uv)), fraction[:, 0]/2, .5+fraction[:, 1]/2))


def _curves(sample, uv, progress, height, count):
    t = np.linspace(0., 1., count)[None, :, None]
    step = (count-1)//12
    i = np.arange(count)//step
    f = (progress[:, i] + (progress[:, np.minimum(i+1, 12)]-progress[:, i]) *
         (np.arange(count) % step)/step)[:, :, None]
    left = uv[:, 0, None]*(1-t) + uv[:, 3, None]*t
    right = uv[:, 1, None]*(1-t) + uv[:, 2, None]*t
    paths = []
    for fraction, sign in ((f, 1), (1-f, -1)):
        pos = left + fraction*(right-left)
        # Recompute the normal along the helix, including scanned sleeves.
        du = np.array([1e-6, 0.])
        dv = np.array([0., 1e-6])
        normal = np.cross(sample(pos+du)-sample(pos-du), sample(pos+dv)-sample(pos-dv))
        normal /= np.maximum(np.linalg.norm(normal, axis=-1, keepdims=True), 1e-25)
        paths.append(sample(pos) + sign*normal*height[:, None, None]*np.sin(np.pi*t)**2)
    return np.stack(paths, axis=1)


def helices(points, crossings, lift, *, params=None, surface=None, sphere=False,
            torus=False, radial_step=None):
    """Trace paired diagonals in local surface coordinates. Preserve edge IDs."""
    result = {}
    for start in range(0, len(crossings), 512):
        rows = np.asarray(crossings[start:start+512])
        corners = points[rows[:, :4]]
        pitch = np.linalg.norm(np.roll(corners, 1, axis=1)-corners, axis=-1).min(axis=1)
        if radial_step is not None:
            pitch = np.minimum(pitch, radial_step)
        height = rows[:, 4]*pitch*lift/100
        if params is not None:
            uv = np.array([[params[k][:2] for k in row[:4]] for row in rows])
        else:
            x, y, z = np.moveaxis(corners, 2, 0)
            angle = np.arctan2(y, x)/(2*np.pi)
            level = np.arctan2(z, np.hypot(x, y)) if sphere else z
            uv = np.stack((angle, level), axis=-1)
            radius = np.linalg.norm(corners[:, 0, :3 if sphere else 2], axis=1)
        # The final cell crosses the periodic seam, even for unequal spacing.
        uv[:, 1, 0] += uv[:, 1, 0] < uv[:, 0, 0]
        uv[:, 2, 0] += uv[:, 2, 0] < uv[:, 3, 0]
        if torus:
            uv[:, 3, 1] += uv[:, 3, 1] < uv[:, 0, 1]
            uv[:, 2, 1] += uv[:, 2, 1] < uv[:, 1, 1]

        def sample(q):
            u, v = q[..., 0], q[..., 1]
            if surface is not None:
                return surface(u, v)
            r = radius[ids, None]
            rho = r*np.cos(v) if sphere else r
            return np.stack((rho*np.cos(2*np.pi*u), rho*np.sin(2*np.pi*u),
                             r*np.sin(v) if sphere else v), axis=-1)

        ids = np.arange(len(rows))
        progress = _progress(sample, uv)
        for count in (13, 25, 49):
            paths = _curves(sample, uv[ids], progress[ids], height[ids], count)
            # Second differences estimate the midpoint error of a chord.
            error = np.linalg.norm(np.diff(paths, n=2, axis=2), axis=-1).max(axis=(1, 2))/8
            refine = (error > .002*pitch[ids]) & (count < 49)
            for index, pair in zip(ids[~refine], paths[~refine]):
                for (a, b), line in zip(rows[index, :4].reshape(2, 2).T, pair):
                    line[0], line[-1] = points[a], points[b]
                    result[min(a, b), max(a, b)] = line if a < b else line[::-1]
            ids = ids[refine]
            if not len(ids):
                break
    return result



def fill_transitions(points, edges, spans, params, surface, *, torus=False):
    """Follow the parent on polar fans and transitions between unequal rings."""
    for a, b in edges - spans.keys():
        if a not in params or b not in params:
            continue
        start, end = np.array([params[a][:2], params[b][:2]], dtype=float)
        if np.isnan(start[0]):
            start[0] = end[0]
        if np.isnan(end[0]):
            end[0] = start[0]
        if not np.isfinite(start[0]):
            continue
        end[0] -= round(end[0]-start[0])
        if torus:
            end[1] -= round(end[1]-start[1])
        uv = np.linspace(start, end, 25)
        path = surface(uv[:, 0], uv[:, 1])
        path[0], path[-1] = points[a], points[b]
        spans[a, b] = path
