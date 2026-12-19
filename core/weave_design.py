"""Shape-local design settings and normalized, interchangeable profiles."""

from copy import deepcopy
import json
from .weave_units import MIN_SIZE_MM
import numpy as np

from .weave_density import checked_curve, curve_values, weights
from .weave_surfaces import PATTERNS, surface_height

PRESETS = (
    "Constant",
    "Increasing",
    "Decreasing",
    "Centre",
    "Ends",
    "Hourglass",
    "Sine",
    "Gaussian",
    "Exponential",
    "Logarithmic",
    "Asymmetric",
)
SIDES = ("Auto", "Open", *PATTERNS)


def preset(index):
    x = np.linspace(0, 1, 9)
    y = (
        np.ones_like(x),
        0.5 + x,
        1.5 - x,
        1 + np.sin(np.pi * x) ** 2,
        1 + np.cos(np.pi * x) ** 2,
        0.5 + 2 * (x - 0.5) ** 2,
        1 + 0.4 * np.sin(2 * np.pi * x),
        1 + np.exp(-(((x - 0.5) / 0.19) ** 2)),
        np.exp(x - 0.5),
        0.5 + np.log1p(x * 1.71828),
        1 + 0.6 * np.exp(-(((x - 0.3) / 0.17) ** 2)),
    )[index]
    return dict(enabled=True, method="PCHIP", rows=np.column_stack((100 * x, y)).round(6).tolist())


def defaults():
    return dict(
        axis="Z",
        mm=False,
        percent=False,
        polar=[0.0, 0.0],
        sides=["Auto"] * 4,
        adaptive=False,
        thickness={"curves": {}},
        limits=[MIN_SIZE_MM, 10000.0],
        tips=[100.0, 100.0],
        plates=[[0.0, 0.0], [0.0, 0.0]],
        material=1.24,
        fem=[0.5, 2.0, 0.3, 0.1],
        clearance=0.0,
        overlay=False,
        color=0,
    )


def checked_design(data):
    out = defaults()
    if not isinstance(data, dict) or data.keys() - out.keys():
        raise ValueError
    out.update(deepcopy(data))
    if (
        out["axis"] not in ("X", "Y", "Z")
        or any(type(out[k]) is not bool for k in ("mm", "percent", "adaptive", "overlay"))
        or len(out["sides"]) != 4
        or any(m not in SIDES for m in out["sides"])
        or type(out["color"]) is not int
        or not 0 <= out["color"] <= 2
        or len(out["plates"]) != 2
    ):
        raise ValueError
    for pair, lo, hi in [
        (out["limits"], MIN_SIZE_MM, 10000),
        (out["tips"], 10, 400),
        (out["polar"], 0, 85),
        ([out["material"], out["clearance"]], 0, 10000),
        *((p, 0, 10000) for p in out["plates"]),
    ]:
        if (
            not isinstance(pair, list)
            or len(pair) != 2
            or any(type(a) not in (int, float) or not lo <= a <= hi for a in pair)
        ):
            raise ValueError
    if out["limits"][0] > out["limits"][1]:
        raise ValueError
    fem = out["fem"]
    if (
        not isinstance(fem, list)
        or len(fem) != 4
        or any(
            type(x) not in (int, float) or not lo <= x <= hi
            for x, lo, hi in zip(fem, (MIN_SIZE_MM, 0.0001, -0.99, 0.001), (10000, 10000, 0.499, 1))
        )
    ):
        raise ValueError("Invalid FEM settings")
    thickness = out["thickness"]
    if (
        not isinstance(thickness, dict)
        or set(thickness) != {"curves"}
        or not isinstance(thickness["curves"], dict)
    ):
        raise ValueError("Invalid thickness profiles")
    for axis, curve in thickness["curves"].items():
        if axis not in ("Z", "R", "theta"):
            raise ValueError
        checked_curve(axis, curve)
    return out


def dimensions(shape, size):
    x, y, z = size
    if shape == "Torus":
        return (x + 2 * y, x + 2 * y, y)
    return x, y if shape in ("Box", "Superellipsoid", "Wrap") else x, surface_height(shape, size)


def frame(shape, size, axis):
    k = "XYZ".index(axis)
    order = [(k + 1) % 3, (k + 2) % 3, k]
    return order, tuple(dimensions(shape, size)[i] for i in order)


def _ring_count(shape, divisions):
    return divisions[2 if shape in ("Box", "Cube") else 1] + 1


def topology(shape, divisions, design, density, volume, wall, caps):
    """Adapt total counts to mean weight; vary ring cardinality with local axial demand."""
    args = {}
    if shape in ("Cube", "Box") and any(m != "Auto" for m in design["sides"]):
        args["sides"] = design["sides"]
    if shape == "Sphere" and any(design["polar"]):
        args["polar"] = design["polar"]
    if design["adaptive"]:
        t = np.linspace(0, 100, 201)

        def weight(key):
            c = (density or {}).get("curves", {}).get(key)
            return curve_values(c, key, t) if c and c["enabled"] else np.ones_like(t)

        z = weight("Z")
        if shape in ("Sphere", "Superellipsoid"):
            z *= weight("latitude")
        if shape == "Torus":
            z *= weight("tube")
        z *= weights(t, 0, [b for b in density["bands"] if b[5] == 360])
        box = shape in ("Cube", "Box")
        factors = (
            [weight("X"), weight("Y"), z]
            if box
            else [weight("theta"), z, weight("R") if volume else np.ones_like(t)]
        )
        divisions = tuple(
            max(lo, round(n * f.mean()))
            for n, f, lo in zip(divisions, factors, (3, 4 if shape in ("Torus", "Capsule") else 2, 1))
        )
        u = divisions[0]
        if (wall or volume) and np.ptp(z) > 0.001:
            levels = np.linspace(0, 100, _ring_count(shape, divisions))
            ring = np.maximum(
                np.rint(u * np.sqrt(np.interp(levels, t, z) / z.mean())), 3
            ).astype(int)
            ring[[0, -1]] = u
            if np.any(ring != u):
                args["rings"] = ring.tolist()
    return divisions, args


def topology_key(args):
    return json.dumps(args, sort_keys=True, separators=(",", ":"))


def validate_topology(args, shape, divisions):
    if not isinstance(args, dict) or args.keys() - {"rings", "polar", "sides"}:
        raise ValueError
    if "rings" in args:
        ring = args["rings"]
        if (
            shape
            not in (
                "Sphere",
                "Cylinder",
                "Cube",
                "Box",
                "Torus",
                "Capsule",
                "Cone",
                "Superellipsoid",
                "Hyperboloid",
                "Spline",
                "Wrap",
            )
            or len(ring) != _ring_count(shape, divisions)
            or ring[0] != divisions[0] or ring[-1] != divisions[0]
            or any(type(n) is not int or n < 3 for n in ring)
        ):
            raise ValueError
    checked_design({k: val for k, val in args.items() if k != "rings"})
    return args


def thickness_factor(points, design, bounds):
    """Scale material cross sections in the finished model coordinate system."""
    lo, hi = bounds
    mid = (lo + hi) / 2
    xy = points[:, :2] - mid[:2]
    h = np.clip((points[:, 2] - lo[2]) / max(hi[2] - lo[2], 1e-10), 0, 1)
    result = 1 + (design["tips"][0] / 100 - 1) * (1 - h) ** 8 + (design["tips"][1] / 100 - 1) * h**8
    for key, curve in design["thickness"]["curves"].items():
        if not curve["enabled"]:
            continue
        if key == "Z":
            pos = h
        elif key == "R":
            pos = np.linalg.norm(xy, axis=1) / max(np.max(hi[:2] - lo[:2]) / 2, 1e-10)
        else:
            pos = (np.arctan2(xy[:, 1], xy[:, 0]) / (2 * np.pi)) % 1
        result *= curve_values(curve, key, 100 * pos.clip(0, 1))
    return result


def variable(design):
    return bool(
        design["thickness"]["curves"] or design["tips"] != [100, 100] or design["limits"] != [MIN_SIZE_MM, 10000]
    )


def plate_frames(shape, size, design, transform):
    """Transformed centre and two local half axes of each planar cap."""
    if shape not in ("Cube", "Box", "Cylinder", "Cone", "Hyperboloid", "Spline"):
        return []
    a, b, h = np.asarray(dimensions(shape, size)) / 2
    frames = []
    for i, (depth, hole) in enumerate(design["plates"]):
        if not depth or (i and shape == "Cone"):
            continue
        z = h if i else -h
        c, x, y = transform(np.array([[0.0, 0, z], [a, 0, z], [0, b, z]]))
        frames.append((c, x - c, y - c, depth, hole, shape in ("Cube", "Box"), 1 if i else -1))
    return frames
