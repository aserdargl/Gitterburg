"""Native boundary and modifier parameters and diagnostic text."""

CAD_BOUNDARIES = ("Cuboid", "Cylindrical", "Spherical")
CAD_DIMENSION_KEYS = ("length", "width", "height")
CAD_DIMENSION_NOTICE = "Native CAD requires finite positive dimensions and cell size."
CAD_BOUNDARY_NOTICE = "Native CAD boundary must fit inside the sample dimensions."
CAD_SANDWICH_PARAMETER_NOTICE = "Sandwich requires finite positive panel thickness, no greater than its sample axis, and finite non-negative rounding."
CAD_ROUNDING_NOTICE = "Requested CAD sandwich rounding could not be constructed without changing the existing material. Reduce the rounding radius."
CAD_LAYER_PARAMETER_NOTICE = "Boundary layers require finite positive thickness, a selected side and Inward or Outward direction."
CAD_GEOMETRY_TOLERANCE = 1e-7
CAD_VOLUME_TOLERANCE = 1e-7
CAD_MODIFIER_STAGE = "CAD: constructing panels and boundary layers"
CAD_AXIS_SIDES = (("xmin", "xmax"), ("ymin", "ymax"), ("zmin", "zmax"))
CAD_SUPPORTED_MODIFIERS = ("sandwich_enabled", "boundary_layers_enabled", "negative_geometry")

