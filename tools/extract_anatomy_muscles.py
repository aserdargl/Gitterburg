"""Export muscle sources only for the offline tissue voxelizer."""
from pathlib import Path
import sys

import bpy
import numpy as np


def extract(source, destination):
    bpy.ops.wm.open_mainfile(filepath=str(source.resolve()), use_scripts=False)
    arrays = {}
    for obj in bpy.data.collections["4: Muscular system"].objects:
        groups = {c.name for c in obj.users_collection}
        if obj.type != "MESH" or not obj.data.polygons or "Muscles" not in groups:
            continue
        mesh = obj.data
        mesh.calc_loop_triangles()
        points = np.array([list(obj.matrix_world @ v.co) for v in mesh.vertices])*1000
        faces = np.array([list(t.vertices) for t in mesh.loop_triangles])
        region = "Neck"
        for label, area in (("Left upper limb", "Arm.l"), ("Right upper limb", "Arm.r"),
                            ("Left lower limb", "Leg.l"), ("Right lower limb", "Leg.r"),
                            ("Head", "Head"), ("Trunk", "Trunk")):
            if label in groups:
                region = area
                break
        key = region + "/" + obj.name
        arrays["p"+key] = points.astype("f4")
        arrays["f"+key] = faces.astype("i4")
    np.savez(destination, **arrays)


if __name__ == "__main__":
    extract(Path(sys.argv[1]), Path(sys.argv[2]))
