"""Validate imported CAD provenance before choosing native clipping."""

from services.production_model_constants import CAD_IMPORTED_NOTICE

CAD_IMPORTED_SETTING_NOTICE = "Native imported CAD clipping does not yet support boundary padding, preserved shell thickness, or added boundary layers."


def cad_import_problem(values):
    """Reject missing or stale B-reps and unsupported imported-boundary modifiers."""
    imported = values.get("imported_geometry")
    if imported is None:
        return None
    source = getattr(imported, "step_native_source", None)
    if source is None:
        return CAD_IMPORTED_NOTICE
    faces = imported.mesh.faces.reshape(-1, 4)[:, 1:]
    if not source.matches(imported.mesh.points, faces):
        return CAD_IMPORTED_NOTICE
    if values.get("boundary_padding") or values.get("cad_preserve_shell_thickness") or values.get("boundary_layers_enabled"):
        return CAD_IMPORTED_SETTING_NOTICE
    return None

