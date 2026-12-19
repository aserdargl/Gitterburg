"""Parametric surfaces and repeats used by the indexed Weave network."""
import numpy as np

from .weave_density import meridian_metric, weights, axial_mass, active_curve

# Append only. Saved projects use the original indices.
SURFACES = ("Torus", "Cone", "Capsule", "Hyperboloid", "Superellipsoid", "Spline")
SHAPES = ("Sphere", "Cylinder", "Cube", "Box", *SURFACES, "Wrap")
HELICAL = "Adaptive Helix"
PATTERNS = ("Grid", "Cross", "Nodes", "Woven", "Twill", "Basket", "Chevron",
            "Spiral R", "Spiral L", "Triangles", "Custom", "Reverse Woven", HELICAL)
INTERLACED = ("Woven", "Twill", "Basket", "Custom", "Reverse Woven", HELICAL)
DEFAULT_TILE = [int((i-j) % 4 < 2) for j in range(4) for i in range(4)]


CAP_COUNT = {"Cylinder": 2, "Cube": 2, "Box": 2, "Cone": 1, "Hyperboloid": 2, "Spline": 2}


def cap_modes(shape):
    modes = ("Auto", "Open", "Grid", "Cross", "Woven", "Twill", "Basket", "Triangles")
    if shape not in ("Cube", "Box"):
        modes += ("Radial",)
    return (*modes, "Reverse Woven")


def checked_caps(shape, caps):
    if (not isinstance(caps, (tuple, list)) or len(caps) != CAP_COUNT.get(shape, 0)
            or any(mode not in cap_modes(shape) for mode in caps)):
        raise ValueError("Invalid surface pattern")
    return tuple(caps)


def cap_pattern(shape, pattern, mode):
    if mode != "Auto":
        return mode
    if shape == "Spline":
        return "Open"
    if shape in ("Cube", "Box") or pattern == "Nodes":
        return pattern
    return "Radial"


def over(pattern, i, j, tile):
    if pattern == "Custom":
        return tile[4*(j % 4)+i % 4]
    if pattern == "Twill":
        return (i-j) % 4 < 2
    if pattern == "Basket":
        return (i//2 + j//2) % 2 == 0
    # Both diagonal families advance one row per crossing.
    return (j + (pattern in ("Reverse Woven", HELICAL))) % 2


def surface_height(shape, size):
    x, y, z = size
    if shape == "Torus":
        return y
    if shape == "Capsule":
        return z+x
    return x if shape in ("Sphere", "Cube") else z


def _power(value, exponent):
    value = np.where(np.abs(value) < 1e-14, 0., value)
    return np.sign(value)*np.abs(value)**exponent


def surface_xyz(shape, size, angle, t, exponent, waist):
    """Evaluate meridians in bottom-to-top order, looping around a torus tube."""
    x, y, z = size
    radius = x/2
    height = z*(t-.5)
    ca, sa = np.cos(angle), np.sin(angle)
    if shape == "Torus":
        # Clear bore diameter x and tube diameter y always give a ring torus.
        radius = (x+y)/2 + y/2*np.sin(2*np.pi*t)
        height = -y/2*np.cos(2*np.pi*t)
    elif shape == "Cone":
        radius = radius*(1-t)
    elif shape == "Capsule":
        # Allocate a quarter of the parameter to each hemisphere.
        phi = 2*np.pi*(t-np.clip(t, .25, .75))
        height = z*np.clip(2*t-1, -.5, .5) + radius*np.sin(phi)
        radius = radius*np.cos(phi)
    elif shape == "Hyperboloid":
        ratio = waist/100
        radius = radius*np.sqrt(ratio**2+(1-ratio**2)*(2*t-1)**2)
    elif shape == "Superellipsoid":
        latitude = np.pi*(t-.5)
        ring = _power(np.cos(latitude), exponent)
        return np.stack(np.broadcast_arrays(radius*ring*_power(ca, exponent),
                                             y/2*ring*_power(sa, exponent),
                                             z/2*_power(np.sin(latitude), exponent)), axis=-1)
    return np.stack(np.broadcast_arrays(radius*ca, radius*sa, height), axis=-1)


def surface_grid(shape, size, u, v, density, profile, exponent, waist, angles=None):
    if angles is None:
        angles = np.arange(u)*2*np.pi/u
    angles = angles[:u, None]
    t = np.broadcast_to(np.linspace(0, 1, v+1), (u, v+1)).copy()
    if density and (density["mode"] != "Uniform" or any(b[-1] for b in density["bands"])
                    or any(active_curve(density, axis) for axis in ("Z", "latitude", "tube"))):
        samples = np.linspace(0, 1, 1025)
        paths = surface_xyz(shape, size, angles, samples, exponent, waist)
        height = surface_height(shape, size)
        metric = meridian_metric(paths, height, profile, density["mode"])
        h = 50+50*(paths[0, :-1, 2]+paths[0, 1:, 2])/height
        metric *= axial_mass(density, shape, h, samples)
        for i in range(u):
            mass = metric*weights(h, np.degrees(angles[i, 0]), density["bands"])
            cumulative = np.r_[0., mass.cumsum()]
            t[i] = np.interp(t[i]*cumulative[-1], cumulative, samples)
    return surface_xyz(shape, size, angles, t, exponent, waist), t
