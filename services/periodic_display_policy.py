"""Deny-by-default eligibility for translation-only viewport geometry."""

from math import isfinite, isclose


# Unknown keys are rejected, including future geometry modifiers. Disabled
# modifiers are deliberately accepted only when explicitly audited here.
BASE_KEYS = frozenset({
    "length", "width", "height", "cell", "mesh", "boundary", "radius",
    "density", "tpms", "lattice_family", "thickness_control_mode",
    "field_thickness", "tpms_morphology", "tpms_solid_phase",
    "retain_mesh_chunks", "streamed_generation_requested", "preview",
    "point_budget", "direct_geometry", "preview_memory_optimized",
    "production_model", "generation_format", "cad_surface_tolerance",
    "z_origin_mode", "custom_equation", "lattice_variant", "unit_cell_system",
    "unit_cell_b_over_a", "unit_cell_c_over_a", "node_sphere_diameter_mm",
    "node_junction_shape", "sandwich_thickness", "sandwich_axis", "sandwich_rounding_mm",
    "sandwich_size_x", "sandwich_size_y", "sandwich_size_z",
    "boundary_layer_thickness", "boundary_layer_direction", "boundary_layer_sides",
    "wall_layer_thickness", "wall_layer_gap", "wall_layer_count",
    "mesh_representation", "adaptive_tetra_interior", "_auto_mesh_active",
    "_auto_mesh_estimated_points", "_auto_mesh_feature_limited",
    "_direct_geometry", "_preview", "_point_budget", "cad_surface_tolerance_mm",
})
DISABLED_KEYS = frozenset({
    "custom_enabled", "twist_enabled", "twist_after_generated",
    "sandwich_enabled", "boundary_layers_enabled", "wall_layers_enabled",
    "core_layers_enabled", "core_layer_coordinates_enabled", "node_spheres_enabled",
    "center_gap_enabled", "negative_geometry", "fdm_enabled",
    "fdm_layer_thickness_enabled", "fdm_nozzle_diameter_enabled",
    "grad_x", "grad_y", "grad_z", "gradient_helical_enabled",
})
STRUCTURES = {
    "tpms": frozenset({"Gyroid", "S. Primitive", "S. Diamond"}),
    "lattice": frozenset({"Cubic", "BCC", "FCC", "Octet Truss"}),
}
MAX_INSTANCES = 1_000_000
MAX_CELL_INTERVALS = 256


def periodic_display_eligible(mode: str, values: dict) -> bool:
    """Accept only audited periodic structures, scalar pitch and whole Cuboids."""
    if mode not in {"Normal", "TPMS", "Lattice"}:
        return False
    if set(values) - BASE_KEYS - DISABLED_KEYS:
        return False
    if any(values.get(key) for key in DISABLED_KEYS):
        return False
    if values.get("boundary") != "Cuboid" or values.get("direct_geometry") or values.get("_direct_geometry"):
        return False
    family = values.get("lattice_family", "tpms")
    if values.get("tpms") not in STRUCTURES.get(family, ()):
        return False
    if values.get("production_model", "mesh") != "mesh" or values.get("generation_format") == "STEP":
        return False
    if values.get("mesh_representation", "surface") != "surface":
        return False
    if values.get("z_origin_mode", "positive") != "positive":
        return False
    if values.get("lattice_variant", "Strut") != "Strut":
        return False
    if values.get("unit_cell_system", "Cubic") != "Cubic":
        return False
    if values.get("node_sphere_diameter_mm", 0.) != 0.:
        return False
    if values.get("tpms_morphology", "Sheet") not in {"Sheet", "Solid"}:
        return False
    if values.get("tpms_solid_phase", "Phase A") not in {"Phase A", "Phase B"}:
        return False
    control = values.get("thickness_control_mode", "density")
    if control not in {"density", "thickness"}:
        return False
    try:
        cell = float(values["cell"])
        lengths = [float(values[key]) for key in ("length", "width", "height")]
        spacing = float(values["mesh"])
        density = float(values.get("density", 30.0))
        thickness = float(values.get("field_thickness", 1.0))
    except (TypeError, ValueError, KeyError):
        return False
    if not all(isfinite(v) and v > 0 for v in [cell, spacing, *lengths, thickness]):
        return False
    if not isfinite(density) or not 0 < density < 100:
        return False
    counts = [length / cell for length in lengths]
    return all(isclose(n, round(n), abs_tol=1e-8, rel_tol=0) and n >= 1 for n in counts)


def periodic_render_allowed(window) -> bool:
    """Real geometry is required by inspection and advanced display tools."""
    from services.streamed_generation_settings import streamed_generation_enabled

    if not streamed_generation_enabled():
        return False
    flags = ("section_enabled", "csa_enabled", "gradient_enabled", "field_view_enabled",
             "surface_mesh_edges_enabled", "designer_render_enabled")
    if any(getattr(window, key, False) for key in flags):
        return False
    material_overlay = getattr(window, "_physical_core_material_overlay_active", None)
    if callable(material_overlay) and material_overlay():
        return False
    button = getattr(window, "surface_select_button", None)
    return not (button is not None and button.isChecked())


def model_geometry_signature(model):
    """Detect replaced geometry after features, transforms or materialization."""
    return tuple(id(getattr(model, name, None)) for name in ("vertices", "faces", "mesh_chunks"))


def periodic_display_for_model(model):
    """A display candidate belongs only to the geometry that was checked."""
    display = getattr(model, "periodic_display", None)
    if display is not None and display.model_signature == model_geometry_signature(model):
        return display
    return None
