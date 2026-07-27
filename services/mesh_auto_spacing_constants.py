AUTO_MESH_CELL_SAMPLE_COUNT = 30
AUTO_MESH_THICKNESS_SAMPLE_COUNT = 4
AUTO_MESH_ACTIVE_KEY = "_auto_mesh_active"
AUTO_MESH_ESTIMATED_POINTS_KEY = "_auto_mesh_estimated_points"
AUTO_MESH_FEATURE_LIMITED_KEY = "_auto_mesh_feature_limited"
AUTO_MESH_WARNING_TEMPLATE = (
    "Topology-preserving Auto Mesh requires approximately {points:,} grid points "
    "at {spacing:.4g} mm spacing. Streaming is used only above the active "
    "hardware memory target. Generation can still take a long time."
)

AUTO_MESH_CELL_KEYS = frozenset({
    "cell",
    "cell_x",
    "cell_y",
    "cell_z",
    "primary_cell",
    "secondary_cell",
    "interphase_cell",
})
AUTO_MESH_THICKNESS_KEYS = frozenset({
    "boundary_layer_thickness",
    "center_gap_mm",
    "field_thickness",
    "interphase_thickness",
    "plate_thickness",
    "rib_depth",
    "rib_width",
    "surface_thickness",
    "wall_layer_gap",
    "wall_layer_thickness",
})
