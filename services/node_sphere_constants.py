"""Shared settings for solid truss junction spheres."""

NODE_SPHERE_DIAMETER_KEY = "node_sphere_diameter_mm"
NODE_JUNCTION_SHAPE_KEY = "node_junction_shape"
NODE_JUNCTION_NONE = "None"
NODE_JUNCTION_SPHERE = "Sphere"
NODE_JUNCTION_ROUNDED_CUBE = "Rounded Cube"
NODE_JUNCTION_OCTAHEDRON = "Octahedron"
NODE_JUNCTION_SHAPES = (
    NODE_JUNCTION_NONE,
    NODE_JUNCTION_SPHERE,
    NODE_JUNCTION_ROUNDED_CUBE,
    NODE_JUNCTION_OCTAHEDRON,
)
NODE_JUNCTION_DEFAULT_SHAPE = NODE_JUNCTION_SPHERE
NODE_SPHERE_DEFAULT_DIAMETER = 0.0
NODE_SPHERE_HALF = 0.5
NODE_ROUNDED_CUBE_RADIUS_RATIO = 0.15
NODE_SPHERE_TOLERANCE = 1e-9
NODE_SPHERE_DECIMALS = 9
NODE_SPHERE_MODES = frozenset({"Normal", "Gradient", "Anisotropic"})
NODE_SPHERE_TOOLTIP = (
    "Overall junction size in mm; 0 or None disables junction geometry. "
    "Strut thickness is preserved, so total relative density can increase."
)

