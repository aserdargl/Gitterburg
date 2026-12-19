"""Build exterior body patches from the same pinned blend as build_anatomy_atlas."""
from pathlib import Path
import sys

import bpy
import numpy as np


def region(name):
    n = name[:-2].lower()
    if any(w in n for w in ("arm", "elbow", "bicipital", "cubital", "wrist", "hand", "palm",
                            "deltoid region", "radial foveola")) or n in ("nail plate", "perionyx"):
        return "Arm" + name[-2:]
    if any(w in n for w in ("thigh", "knee", "leg", "ankle", "foot", "femoral", "popliteal", "heel",
                            "sole", "malleol", "metatarsal", "hallucial", "hip region", "gluteal")):
        return "Leg" + name[-2:]
    if any(w in n for w in ("neck", "carotid", "sternocleidomastoid", "muscular triangle",
                            "submental", "submandibular", "supraclavicular")):
        return "Neck"
    if any(w in n for w in ("thorax", "abdom", "mammary", "pectoral", "gastric", "umbilic", "inguinal",
                            "sacral", "lumbar", "scapular", "auscultation", "hypochondriac",
                            "presternal", "vertebral", "infraclavicular")):
        return "Trunk"
    if n not in ("anal region", "urogenital region", "hairs of eyebrow", "eyelashes"):
        return "Head"


def build(source):
    bpy.ops.wm.open_mainfile(filepath=str(source.resolve()), use_scripts=False)
    parts = {}
    for obj in bpy.data.collections["9: Regions of human body"].objects:
        if obj.type != "MESH" or not obj.data.polygons or not obj.name.endswith((".l", ".r")):
            continue
        label = region(obj.name)
        if not label:
            continue
        mesh = obj.data
        mesh.calc_loop_triangles()
        points = np.array([list(obj.matrix_world @ v.co) for v in mesh.vertices])*1000
        faces = np.array([list(t.vertices) for t in mesh.loop_triangles])
        if obj.matrix_world.determinant() < 0:
            faces = faces[:, ::-1]
        parts.setdefault(label, []).append((points, faces))

    arrays = {}
    for label, meshes in parts.items():
        points = np.vstack([p for p, _ in meshes])
        offsets = np.cumsum([0] + [len(p) for p, _ in meshes])
        faces = np.vstack([f + offset for offset, (_, f) in zip(offsets, meshes)])
        # Weld shared boundaries before computing deformation weights.
        _, first, mapping = np.unique(points.round(2), axis=0, return_index=True, return_inverse=True)
        faces = mapping.ravel()[faces]
        valid = (faces != np.roll(faces, 1, axis=1)).all(axis=1)
        arrays["p"+label] = points[first].astype("f4")
        arrays["f"+label] = faces[valid].astype("i4")
    np.savez_compressed(Path(__file__).resolve().parents[1]/"assets/anatomy/skin.npz", **arrays)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
