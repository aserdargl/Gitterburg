"""Constants shared by the Advanced assembly UI and generation path."""

ADVANCED_ASSEMBLY_MODE = "Advanced"
ARCHITECTURE_REGIONS_MODE = "Architecture Regions"
ADVANCED_ASSEMBLY_PHYSICAL_KEY = "advanced_assembly_physical"
ADVANCED_ASSEMBLY_SOURCE_INDEX_KEY = "advanced_assembly_source_index"
ADVANCED_GRADIENT_ENABLED_KEY = "advanced_gradient_enabled"
ADVANCED_GRADIENT_SCOPE_KEY = "advanced_gradient_scope"
ADVANCED_GRADIENT_TARGET_KEY = "advanced_gradient_target"
ADVANCED_GRADIENT_CONFIG_KEY = "advanced_gradient_config"
ADVANCED_GRADIENT_WHOLE = "Whole Assembly"
ADVANCED_GRADIENT_SELECTED = "Selected Part"
ASSEMBLY_HYBRID_ENABLED_KEY = "assembly_hybrid_enabled"
ASSEMBLY_GRADIENT_ENABLED_KEY = "assembly_gradient_enabled"
ASSEMBLY_FEATURE_ORDER_KEY = "assembly_feature_order"
ASSEMBLY_PARTS_KEY = "assembly_parts"
ASSEMBLY_PARTS_PLACED_KEY = "assembly_parts_placed"
def generation_mode(mode: str, values: dict | None = None) -> str:
    """Return the shared generation engine mode for an Advanced assembly."""
    if mode in {"Normal", "Anisotropic", "Graded", "Shift", "Hierarchic", "Custom Field"} and values and values.get("truss_gradient"):
        return "Gradient"
    if mode == "Normal" and values and values.get("truss_chain"):
        # Choose the appropriate native validator and avoid the uniform beam preview.
        return next(key for key in ("Graded", "Anisotropic", "Hierarchic", "Shift", "Wall Layers")
                    if key in values["truss_chain"])
    if mode == ADVANCED_ASSEMBLY_MODE:
        if values is None or values.get(ASSEMBLY_HYBRID_ENABLED_KEY) or values.get(ASSEMBLY_PARTS_KEY):
            return "Hybrid"
        return "Gradient" if values.get(ASSEMBLY_GRADIENT_ENABLED_KEY) else "Normal"
    return "Hybrid" if mode == ARCHITECTURE_REGIONS_MODE else mode
