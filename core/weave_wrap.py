"""Open elliptic and scanned sleeves. Coordinates are in mm, angles in degrees."""
import numpy as np

from .weave_surfaces import surface_grid

# default, minimum, maximum
FIELDS = {
    "start": (40, -360, 360), "sweep": (280, 5, 360), "upper": (280, 5, 360),
    "twist": (0, -180, 180), "offset": (0, 0, 100),
    "across": (50, 0, 100), "along": (70, 0, 100),
    "width": (25, 1, 90), "height": (20, 1, 90),
    "count": (2, 1, 6), "length": (20, 1, 150), "rise": (6, 1, 50),
}


def checked(data):
    result = {}
    for name, (default, lo, hi) in FIELDS.items():
        value = data.get(name, default)
        if type(value) not in (int, float) or not lo <= value <= hi:
            raise ValueError(name)
        result[name] = value
    if int(result["count"]) != result["count"]:
        raise ValueError("count")
    for name in ("symmetric", "oval", "rim", "rails", "cut", "straps", "scan_on"):
        value = data.get(name, name in ("symmetric", "oval"))
        if type(value) is not bool:
            raise ValueError(name)
        result[name] = value
    scan = data.get("scan")
    if scan is not None:
        scan = np.asarray(scan, dtype=float)
        if scan.shape != (65, 128) or not np.all((scan > 0) & (scan <= 10000)):
            raise ValueError("scan")
        scan = scan.tolist()
    result["scan"] = scan
    if result["scan_on"] and scan is None:
        raise ValueError("scan")
    return result


def scan_sections(filename):
    """Sample the outer radial envelope about the bounding box Z axis."""
    import trimesh
    mesh = trimesh.load_mesh(filename, process=False, skip_materials=True)
    low, high = mesh.bounds
    size = high-low
    if not np.all((size >= .01) & (size <= 10000)):
        raise ValueError("Invalid dimensions")
    mesh.apply_translation(-(high+low)/2)
    angles = np.arange(128)*np.pi/64
    rays = np.stack((np.cos(angles), np.sin(angles)), axis=1)
    rows = []
    for h in np.linspace(-.49999, .49999, 65)*size[2]:
        lines = trimesh.intersections.mesh_plane(mesh, [0, 0, 1], [0, 0, h])[:, :, :2]
        radii = np.zeros(128)
        for start in range(0, len(lines), 2048):
            a, b = lines[start:start+2048].transpose(1, 2, 0)
            dx, dy = b-a
            rx, ry = rays.T[:, :, None]
            det = rx*dy-ry*dx
            with np.errstate(divide="ignore", invalid="ignore"):
                t = (a[0]*ry-a[1]*rx)/det
                r = (a[0]*dy-a[1]*dx)/det
            hits = np.where((t >= -1e-8) & (t <= 1+1e-8) & (det != 0), r, 0)
            radii = np.maximum(radii, hits.max(axis=1))
        if np.any(radii <= 0):
            raise ValueError("Incomplete section")
        rows.append(radii)
    return size, np.round(rows, 5).tolist()


def closed(cfg):
    return cfg["sweep"] == cfg["upper"] == 360


def sampler(size,cfg):
    x,y,z=size
    scan = np.asarray(cfg["scan"]) if cfg["scan_on"] else None

    def sample(s, h, extra=0):
        s,h=np.broadcast_arrays(s,h)
        arc = cfg["sweep"] + h*(cfg["upper"]-cfg["sweep"])
        shift = (cfg["sweep"]-arc)/2 if cfg["symmetric"] else h*cfg["twist"]
        angle = np.radians(cfg["start"] + shift + arc*s)
        ca, sa = np.cos(angle), np.sin(angle)
        if scan is None:
            a, b = x/2, y/2
        else:
            from scipy.ndimage import map_coordinates
            coords = np.array([64*h, np.mod(angle*64/np.pi, 128)])
            a = b = map_coordinates(scan, coords.reshape(2,-1), order=1,
                                    mode="grid-wrap").reshape(angle.shape)
        delta = cfg["offset"] + extra
        return np.stack(((a+delta)*ca, (b+delta)*sa, z*(h-.5)), axis=-1)

    return sample


def sleeve(size, divisions, angles, density, profile, cfg, node, connect, patch, *, rings=None,bands=None):
    u, v, _ = divisions
    x, y, z = size
    loop = closed(cfg)
    columns = u if loop else u+1
    _, levels = surface_grid("Spline", size, columns, v, density, profile, .65, 55, angles)
    sample = sampler(size,cfg)
    # Cut whole cells so that every clipped strand ends on a real frame node.
    i, j = np.indices((u, v))
    dx = abs((i+.5)*100/u-cfg["across"])
    if loop:
        dx = np.minimum(dx, 100-dx)
    dy = abs((j+.5)*100/v-cfg["along"])
    dx, dy = dx*2/cfg["width"], dy*2/cfg["height"]
    score = dx**2+dy**2 if cfg["oval"] else np.maximum(dx, dy)
    removed = cfg["cut"] & (score <= max(1, score.min()))
    if cfg["straps"] and not loop:
        removed[[0,-1]] = False
    if removed.all():
        removed[0] = False
    params, indices = {}, {}
    counts=list(rings) if rings else [u]*(v+1)
    # Keep both edges of the cut aligned with its mask, including adjacent rim cells.
    for j in np.flatnonzero(removed.any(axis=0)):
        counts[j]=counts[j+1]=u
    grids={u:(angles,levels)}
    if rings:
        from .weave_density import redistribute
        for n in set(counts)-{u}:
            az=2*np.pi*redistribute(density,"theta",np.arange(n+1)/n)
            _,lev=surface_grid("Spline",size,n if loop else n+1,v,density,profile,.65,55,az)
            grids[n]=az,lev

    def point(i, j):
        n=counts[j]
        k = i % (n if loop else n+1)
        if i == n and ((j == 0 and cfg["sweep"] == 360) or (j == v and cfg["upper"] == 360)):
            k = 0
        if (k, j) in indices:
            return indices[k, j]
        az,lev=grids[n]
        s, h = az[k]/(2*np.pi), lev[k, j]
        idx = node((k, j), sample(s, h))
        indices[k, j] = idx
        params[idx] = (s, h, k/n if rings else k)
        return idx

    if not rings:
        patch(u,v,point,skip=removed)
    else:
        for j in range(v):
            if counts[j]==counts[j+1]==u:
                patch(u,1,lambda i,k:point(i,j+k),offset=j,skip=removed[:,j:j+1])
            else:
                bands(counts[j:j+2],lambda i,k:point(i,j+k))
                if cfg["rails"] and not loop:
                    connect(point(0,j),point(0,j+1))
                    connect(point(counts[j],j),point(counts[j+1],j+1))
                if cfg["rim"]:
                    for k in (j,j+1):
                        if k in (0,v):
                            for i in range(u):
                                connect(point(i,k),point(i+1,k))
    for i, j in zip(*np.where(~removed)):
        if counts[j]!=u or counts[j+1]!=u:
            continue
        for di, dj, a, b in ((-1,0,(i,j),(i,j+1)), (1,0,(i+1,j),(i+1,j+1)),
                             (0,-1,(i,j),(i+1,j)), (0,1,(i,j+1),(i+1,j+1))):
            ni, nj = i+di, j+dj
            if loop:
                ni %= u
            if not 0 <= ni < u or not 0 <= nj < v:
                border = cfg["rails"] if di else cfg["rim"]
            else:
                border = removed[ni,nj] and (cfg["rails"] or cfg["rim"])
            if border:
                connect(point(*a), point(*b))

    if cfg["straps"] and not loop:
        count = min(int(cfg["count"]), max(1, v//2))
        length = min(max(1, round(v*cfg["length"]/z)), (v-count+1)//count)
        for side in (0, u):
            for n, first in enumerate(np.rint(np.linspace(0, v-length, count) if count > 1
                                              else [(v-length)/2]).astype(int)):
                outer = []
                for j in (first, first+length):
                    anchor = point(counts[j] if side else 0, j)
                    s, h, _ = params[anchor]
                    tip = node(("loop", anchor), sample(s, h, cfg["rise"]))
                    connect(anchor, tip)
                    outer.append(tip)
                connect(*outer)
                for j in range(first, first+length):
                    connect(point(counts[j] if side else 0,j),point(counts[j+1] if side else 0,j+1))
    return params, sample


def paths(points, edges, crossings, lift, params, sample, adaptive=False, torus=False):
    """Follow the surface between nodes, including the final closed interval."""
    keys = [key for key in edges if all(idx in params for idx in key)]
    if not keys:
        return {}
    ends = np.array([[params[i],params[j]] for i,j in keys])
    # The angular density can place adjacent samples more than half a turn apart.
    seam = abs(ends[:,1,2]-ends[:,0,2]) > 1
    if adaptive:
        seam = abs(ends[:,1,2]-ends[:,0,2])>.5
        ends[seam,:,0] += ends[seam,:,2]<.5
        if torus:
            seam = abs(ends[:,1,3]-ends[:,0,3])>.5
            ends[seam,:,1] += ends[seam,:,3]<.5
    else:
        ends[seam,:,0] += ends[seam,:,2] == 0
    ends = ends[:,:,:2]
    t = np.linspace(0,1,13)
    s,h = np.moveaxis(np.linspace(ends[:,0],ends[:,1],13,axis=1),-1,0)
    curves = sample(s,h)
    result = dict(zip(keys,curves))
    for a,b,c,d,sign in crossings:
        corners = points[[a,b,c,d]]
        pitch = np.linalg.norm(corners-np.roll(corners,1,axis=0),axis=1).min()
        normal = np.cross(corners[1]-corners[0],corners[3]-corners[0])
        normal /= max(np.linalg.norm(normal), 1e-20)
        delta = normal*(sign*lift/100*pitch*np.sin(np.pi*t)**2)[:,None]
        result[tuple(sorted((a,c)))] += delta
        result[tuple(sorted((b,d)))] -= delta
    curves[:,[0,-1]] = points[np.array(keys)]
    return result
