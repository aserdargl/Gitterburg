"""Convert the pinned Z-Anatomy Startup.blend with bpy 4.3 (see assets/anatomy)."""
import json
import sys
from pathlib import Path

import bpy
import numpy as np


def build(source, output):
    bpy.ops.wm.open_mainfile(filepath=str(source.resolve()), use_scripts=False)
    arrays = {}
    parts = []
    joints = {c.name: set(c.all_objects) for c in bpy.data.collections
              if "joint" in c.name.lower() and not c.name.startswith("3:")}
    for system in ("1: Skeletal system", "3: Joints"):
        for obj in sorted(bpy.data.collections[system].objects, key=lambda o: o.name):
            if obj.type != "MESH" or not obj.data.polygons or obj.name.endswith(".g"):
                continue  # Ignore leader lines and lettering.
            mesh = obj.data
            mesh.calc_loop_triangles()
            xyz = np.empty((len(mesh.vertices), 3), dtype=np.float32)
            mesh.vertices.foreach_get("co", xyz.ravel())
            faces = np.empty((len(mesh.loop_triangles), 3), dtype=np.int32)
            mesh.loop_triangles.foreach_get("vertices", faces.ravel())
            matrix = np.array(obj.matrix_world)
            if np.linalg.det(matrix[:3, :3]) < 0:
                faces = faces[:, ::-1]
            points = (xyz @ matrix[:3, :3].T + matrix[:3, 3]) * 1000
            groups = [c.name for c in obj.users_collection if c.name not in (system, "Bonus collection")]
            if system.startswith("3:"):
                groups = sorted(set(groups).union(name for name, members in joints.items() if obj in members))
            key = str(len(parts))
            arrays["p" + key] = points.astype("f4")
            arrays["f" + key] = faces
            parts.append([system[0], obj.name, groups])
    output.mkdir(exist_ok=True, parents=True)
    np.savez_compressed(output / "atlas.npz", **arrays)
    lines = [json.dumps(part, separators=(",", ":")) for part in parts]
    (output / "parts.json").write_text("[" + ",\n".join(lines) + "]\n", encoding="utf8")


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(__file__).resolve().parents[1] / "assets/anatomy")
