"""Keep atlas coordinates and independently editable, immutable STL revisions."""
import json
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

import numpy as np

from resources import resource_path
from services.app_data_paths import app_data_dir
from services.anatomy_volumes import LAYERS, depths, geometry

ROOT = resource_path("assets/anatomy")
PARTS = json.loads((ROOT / "parts.json").read_text(encoding="utf8"))
SKINS = ("Arm.l", "Arm.r", "Leg.l", "Leg.r", "Head", "Neck", "Trunk")
PARTS.extend(["9", "Skin "+region, []] for region in SKINS)
PARTS.extend([kind, label+" "+region, [region]] for kind, (label, _, _) in LAYERS.items()
             for region in SKINS)
KINDS = "139" + "".join(LAYERS)
DEFAULT = (100, 100, 100, 0, 0, 0, 0, 0, 0)


@lru_cache(maxsize=128)
def _rest(index, thickness=None):
    kind, _, groups = PARTS[index]
    if kind in LAYERS:
        return geometry(kind, groups[0], thickness or depths(DEFAULT))
    if PARTS[index][0] == "9":
        region = PARTS[index][1].removeprefix("Skin ")
        with np.load(ROOT / "skin.npz") as atlas:
            return atlas["p"+region].astype(float), atlas["f"+region]
    with np.load(ROOT / "atlas.npz", allow_pickle=False) as atlas:
        return atlas[f"p{index}"].astype(float), atlas[f"f{index}"]


def surface(index, values, transforms=None):
    from scipy.spatial.transform import Rotation

    if (not 0 <= index < len(PARTS) or len(values) not in (9, 11) or
            not np.isfinite(values).all() or min(values[:3]) <= 0):
        raise ValueError("Invalid anatomy transform")
    kind, _, groups = PARTS[index]
    if kind not in LAYERS and len(values) != 9:
        raise ValueError("Only tissue volumes accept thickness")
    points, faces = _rest(index, depths(values) if kind in LAYERS else None)
    center = (points.max(axis=0) + points.min(axis=0)) / 2
    local = (points - center) * np.array(values[:3]) / 100
    rotation = Rotation.from_euler("xyz", values[3:6], degrees=True)
    result = rotation.apply(local) + center + values[6:9]
    if transforms:
        from .anatomy_motion import deform
        result = deform(index, result, transforms)
    return result, faces.copy()


def mesh_for(index, values, transforms=None):
    import pyvista as pv

    points, faces = surface(index, values, transforms)
    return pv.PolyData.from_regular_faces(points, faces)


def revision(index, values, pose=None, transforms=None):
    if pose and transforms is None:
        from .anatomy_motion import matrices
        transforms = matrices(pose)
    mesh = mesh_for(index, values, transforms)
    folder = app_data_dir() / "anatomy"
    folder.mkdir(exist_ok=True)
    credits = folder / "CREDITS.txt"
    if not credits.exists():
        credits.write_bytes((ROOT / credits.name).read_bytes())
    path = folder / f"ZA_{uuid4().hex}.stl"
    mesh.save(str(path), binary=True)
    path.with_suffix(".json").write_text(json.dumps([PARTS[index][1], values, pose or {}]), encoding="utf8")
    return str(path)


def state(path):
    source = Path(path)
    if not source.name.startswith("ZA_") or source.parent != app_data_dir(create=False) / "anatomy":
        return None
    try:
        name, values, *extra = json.loads(source.with_suffix(".json").read_text(encoding="utf8"))
        from .anatomy_motion import checked
        pose = checked(extra[0]) if extra else {}
        index = next(i for i, part in enumerate(PARTS) if part[1] == name)
        if PARTS[index][0] in LAYERS:
            depths(values)
        elif len(values) != 9:
            return None
        if len(values) in (9, 11) and np.isfinite(values).all() and min(values[:3]) > 0:
            return index, values, pose
    except (OSError, StopIteration, TypeError, ValueError):
        return None


def settings(path):
    saved = state(path)
    return saved[:2] if saved else None
