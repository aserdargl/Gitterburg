"""Shared production backend identifiers and CAD limits."""

PRODUCTION_MODEL_KEY = "production_model"
MESH_PRODUCTION = "mesh"
CAD_PRODUCTION = "cad"
PRODUCTION_BUTTON_TEXT = "Model: {label}"
PRODUCTION_BUTTON_LABELS = {MESH_PRODUCTION: "Mesh", CAD_PRODUCTION: "CAD"}
PRODUCTION_BUTTON_WIDTH = 112
PRODUCTION_MODEL_ITEMS = ((MESH_PRODUCTION, "Mesh (current)"), (CAD_PRODUCTION, "CAD (B-Rep)"))
PRODUCTION_TOOLTIP = "Production model: {label}"
CAD_SUPPORT_NOTICE = (
    "STEP constructs native CAD geometry directly. Unsupported settings stop generation. "
    "TPMS currently supports S. Primitive Solid at 50% density inside a cuboid, "
    "up to 27 cells, with an explicit surface tolerance."
)
CAD_MAX_SEGMENTS = 512
CAD_LIMIT_NOTICE = "Native CAD currently supports up to 512 source struts per model."
CAD_INVALID_NOTICE = "CAD construction did not produce a valid closed solid."
CAD_RADIUS_NOTICE = "Native CAD requires a finite strut radius greater than zero and less than half the cell size."
CAD_HALF = 0.5
CAD_DISPLAY_DEFLECTION = 0.02
CAD_BACKEND_LABEL = "Native CAD"
CAD_MODEL_DESCRIPTION = "Analytic struts and nodes, clipped CAD solid"
CAD_DENSITY_DESCRIPTION = "Density target uses sampled calibration; reported density is measured on CAD."
CAD_DIAMETER_SCALE = 2.0
CAD_MODEL_GRID_SHAPE = (2, 2, 2)
CAD_BREP_KIND = "brep"
CAD_STAGES = ("CAD: constructing struts", "CAD: joining solids", "CAD: clipping boundary", "CAD: display tessellation")
CAD_VALIDATION_STAGE = "CAD: checking supported settings"
CAD_TPMS_NOTICE = "Native TPMS CAD currently supports only an unmodified S. Primitive Solid inside a cuboid boundary."
CAD_SETTING_NOTICE = "Native CAD does not support {label}: {actual}. Supported {label}: {expected}."
CAD_IMPORTED_NOTICE = "Native CAD clipping requires an unchanged STEP/IGES solid with a matching CAD snapshot."
CAD_MODIFIER_NOTICE = (
    "Native CAD does not support these enabled features: {features}. "
    "Direct STEP generation requires supported CAD features."
)
CAD_BLOCKED_LABELS = {
    "boundary_layers_enabled": "Boundary layers", "center_gap_enabled": "Center gap",
    "core_layers_enabled": "Core layers", "custom_enabled": "Custom equation", "fdm_enabled": "FDM",
    "negative_geometry": "Negative", "sandwich_enabled": "Sandwich",
    "twist_after_generated": "Twist after generation", "twist_enabled": "Twist", "wall_layers_enabled": "Wall layers",
}
