"""Rasterize Z-Anatomy bone IDs and lighting for offscreen picking (build only)."""
import json
from pathlib import Path

import numpy as np
from numba import njit
from scipy.spatial.transform import Rotation


@njit
def rasterize(points, faces, label, depth, ids, shade):
    for f in faces:
        a, b, c = points[f[0]], points[f[1]], points[f[2]]
        u, v = b-a, c-a
        normal = np.cross(u, v)
        det = normal[2]
        if abs(det) < 1e-8:
            continue
        light = abs(-.34*normal[0]-.45*normal[1]+.8*normal[2])/np.linalg.norm(normal)
        for y in range(max(0, int(min(a[1], b[1], c[1]))), min(len(ids), int(max(a[1], b[1], c[1]))+1)):
            for x in range(max(0, int(min(a[0], b[0], c[0]))), min(ids.shape[1], int(max(a[0], b[0], c[0]))+1)):
                s = ((x-a[0])*v[1]-(y-a[1])*v[0])/det
                t = (u[0]*(y-a[1])-u[1]*(x-a[0]))/det
                if min(s, t, 1-s-t) < 0:
                    continue
                z = a[2]+s*u[2]+t*v[2]
                if z < depth[y, x]:
                    depth[y, x] = z
                    ids[y, x] = label
                    shade[y, x] = 78 + 155*light


def build():
    root = Path(__file__).resolve().parents[1] / "assets/anatomy"
    parts = json.loads((root/"parts.json").read_text())
    output = {}
    with np.load(root/"atlas.npz") as atlas, np.load(root/"skin.npz") as skin:
        for angle in (0, 180, 55, -55):
            depth = np.full((3520, 1600), np.inf)
            ids = np.zeros(depth.shape, dtype=np.uint16)
            shade = np.zeros(depth.shape, dtype=np.uint8)
            view = Rotation.from_euler("z", angle, degrees=True)
            for i, (kind, _, _) in enumerate(parts):
                if kind == "1":
                    xyz = view.apply(atlas[f"p{i}"])[:, [0, 2, 1]] * [2, -2, 2] + [800, 3500, 0]
                    rasterize(xyz, atlas[f"f{i}"], i+1, depth, ids, shade)
            output[f"id{angle}"] = ids
            output[f"shade{angle}"] = shade
            for key in skin.files:
                if not key.startswith("p"):
                    continue
                xyz = view.apply(skin[key])[:, [0, 2, 1]] * [1, -1, 1] + [400, 1750, 0]
                light = np.zeros((1760, 800), dtype=np.uint8)
                rasterize(xyz, skin["f"+key[1:]], 1, np.full(light.shape, np.inf),
                          np.zeros_like(light), light)
                output[f"skin{angle}-{key[1:]}"] = light
    np.savez_compressed(root/"picker.npz", **output)


if __name__ == "__main__":
    build()
