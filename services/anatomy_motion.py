"""Articulated atlas deformation in rest space, millimetres and degrees."""
from functools import lru_cache

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
from scipy.sparse import csr_matrix

from .anatomy_atlas import PARTS, ROOT, _rest, LAYERS
from .anatomy_rig import JOINTS, PARENT, ancestors

INDEX = {name: i for i, (_, name, _) in enumerate(PARTS)}
BONES = tuple(name for kind, name, _ in PARTS if kind == "1")
for bone in BONES:
    if bone != "Sacrum" and bone not in PARENT:
        PARENT[bone] = "Mandible" if bone.startswith("Lower ") else "Occipital bone"


@lru_cache(maxsize=1)
def bones():
    with np.load(ROOT / "atlas.npz") as archive:
        return {name: archive[f"p{INDEX[name]}"] for name in BONES}


@lru_cache(maxsize=None)
def center(key):
    joint = JOINTS[key]
    if joint.pivot:
        return np.array(joint.pivot, dtype=float)
    a, b = bones()[joint.parent], bones()[joint.child]
    distances, indices = cKDTree(a).query(b)
    close = distances <= np.percentile(distances, 6)
    return (a[indices[close]] + b[close]).mean(axis=0) / 2


def transform(axis, degrees, pivot):
    matrix = np.eye(4)
    matrix[:3, :3] = Rotation.from_rotvec(np.asarray(axis) * np.radians(degrees) / np.linalg.norm(axis)).as_matrix()
    matrix[:3, 3] = pivot - matrix[:3, :3] @ pivot
    return matrix


def checked(pose):
    if not isinstance(pose, dict):
        raise ValueError("Invalid pose")
    for key, angle in pose.items():
        if key not in JOINTS or type(angle) not in (float, int):
            raise ValueError("Invalid joint")
        low, high = JOINTS[key].limits
        if not low <= angle <= high:
            raise ValueError(f"{key}: {low} ... {high}")
    return {key: angle for key, angle in pose.items() if angle}


def matrices(pose):
    local = {}
    angles = checked(pose)
    for key in JOINTS:
        if key not in angles:
            continue
        angle = angles[key]
        joint = JOINTS[key]
        pivot = center(key)
        matrix = transform(joint.axis, angle, pivot)
        if key.startswith("Knee"):
            # Coupled internal rotation in the tibial frame, mirrored on the right.
            sign = 1 if key.endswith(".l") else -1
            matrix = matrix @ transform((0, 0, -sign), 8 * min(angle/60, 1), pivot)
            # The patella travels partway around the femur, independently of the tibia.
            local["Patella"+key[-2:]] = np.linalg.inv(matrix) @ transform(joint.axis, .57*angle, pivot)
        local[joint.child] = local.get(joint.child, np.eye(4)) @ matrix
    result = {}
    for bone in BONES:
        world = np.eye(4)
        for node in ancestors(bone):
            if node in local:
                world = local[node] @ world
        result[bone] = world
    return result


def skin_region(bone):
    side = bone[-2:]
    chain = set(ancestors(bone))
    if "Clavicle"+side in chain:
        return "Arm"+side
    if "Hip bone"+side in chain:
        return "Leg"+side
    if "Occipital bone" in chain:
        return "Head"
    if "Vertebra C7" in chain:
        return "Neck"
    return "Trunk"


def selection_indices(items, skin=False, layers=()):
    """Expand joints in click order, with one shared exterior per body region."""
    result = {}
    for item in items:
        joint = isinstance(item, str)
        indices = assembly(item) if joint else (item,)
        result.update(dict.fromkeys(indices))
        if skin or layers:
            bone = JOINTS[item].child if joint else PARTS[item][1]
            region = skin_region(bone)
            if skin:
                result[INDEX["Skin "+region]] = None
            for layer in layers:
                result[INDEX[LAYERS[layer][0]+" "+region]] = None
    return tuple(result)


@lru_cache(maxsize=8)
def skeleton_tree(region=None):
    indices = [i for i, bone in enumerate(BONES) if region is None or skin_region(bone) == region]
    meshes = [bones()[BONES[i]] for i in indices]
    return cKDTree(np.vstack(meshes)), np.repeat(indices, list(map(len, meshes)))


@lru_cache(maxsize=None)
def bindings(index):
    """Bind tissue surfaces to nearby bones, smoothing only along mesh edges."""
    kind, name, groups = PARTS[index]
    points, faces = _rest(index)
    tree, labels = skeleton_tree(name.removeprefix("Skin ") if kind == "9" else None)
    nearest = labels[tree.query(points)[1]]
    ids, columns = np.unique(nearest, return_inverse=True)
    names = [BONES[i] for i in ids]
    weights = np.eye(len(names))[columns]
    side = name[-2:]
    if "Knee joint" in groups:
        # Menisci ride with the plateau. Anchor cruciates by their insertion ends.
        if name.startswith(("Medial meniscus", "Lateral meniscus", "Transverse ligament of knee")):
            return [("Tibia"+side, np.ones((len(points), 1)))]
        if "cruciate ligament" in name:
            z = points[:, 2]
            t = np.clip(((z-z.min()) / np.ptp(z) - .14)/.72, 0, 1)
            t = t*t*(3-2*t)
            return [("Femur"+side, t[:, None]), ("Tibia"+side, (1-t)[:, None])]
    row, col = faces.ravel(), np.roll(faces, 1, axis=1).ravel()
    graph = csr_matrix((np.ones(len(row)), (row, col)), shape=(len(points),)*2)
    graph = graph + graph.T
    graph.setdiag(1)
    degree = np.asarray(graph.sum(axis=1))
    anchors = weights.copy()
    for _ in range(16):
        weights = .97 * (graph @ weights) / degree + .03 * anchors
    return [(bone, weights[:, i:i+1]) for i, bone in enumerate(names)]


def deform(index, points, transforms):
    kind, name, groups = PARTS[index]
    if kind in LAYERS:
        return warp_volume(groups[0], points, transforms)
    influences = [(name, 1)] if kind == "1" else bindings(index)
    result = np.zeros_like(points, dtype=float)
    for bone, influence in influences:
        matrix = transforms[bone]
        result += influence * (points @ matrix[:3, :3].T + matrix[:3, 3])
    return result


@lru_cache(maxsize=7)
def tissue_lattice(region):
    """Assign control points to bones in the same limb in atlas rest space."""
    tree, labels = skeleton_tree(region)
    skin, _ = _rest(INDEX["Skin "+region])
    step = 10.
    origin = skin.min(0) - 3*step
    shape = np.ceil((skin.max(0)-origin)/step).astype(int)+4
    grid = np.indices(shape).reshape(3, -1).T * step + origin
    nearest = labels[tree.query(grid)[1]]
    return origin, step, tuple(shape), nearest


def warp_volume(region, points, transforms):
    """Interpolate rigid transforms, using the same spatial weights on both sides of an interface."""
    from scipy.ndimage import gaussian_filter, map_coordinates

    origin, step, shape, labels = tissue_lattice(region)
    identity = np.eye(4)[:3]
    matrices = np.array([transforms[name][:3] for name in BONES])
    if np.all(matrices[np.unique(labels)] == identity):
        return points
    field = matrices[labels].reshape(*shape, 3, 4)
    field = gaussian_filter(field, sigma=(1.5, 1.5, 1.5, 0, 0), mode="nearest")
    coords = ((points-origin)/step).T
    result = np.zeros_like(points)
    for row in range(3):
        for col in range(4):
            value = map_coordinates(field[..., row, col], coords, order=1, mode="nearest")
            result[:, row] += value if col == 3 else value * points[:, col]
    return result


@lru_cache(maxsize=None)
def assembly(key):
    joint = JOINTS[key]
    names = [joint.parent, joint.child, *joint.extras]
    side = key[-2:] if key.endswith((".l", ".r")) else ""
    for kind, name, groups in PARTS:
        if kind != "3" or joint.group not in groups:
            continue
        if side and name.endswith((".l", ".r")) and not name.endswith(side):
            continue
        if joint.group in ("Knee joint", "Hip joint", "Elbow joint", "Glenohumeral joint",
                           "Ankle joint", "Temporomandibular joint", "Radiocarpal joint"):
            names.append(name)
        elif any(bone == joint.child for bone, _ in bindings(INDEX[name])):
            names.append(name)
    return tuple(INDEX[name] for name in names)
