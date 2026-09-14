"""Resolve committed geometry consistently for mesh and STEP exports."""

EDITED_SURFACE_MODES = frozenset(("Texture Studio", "Pattern"))


def export_geometry_sources(model, mesh, mode, preview_source=None) -> tuple:
    """Prefer committed texture geometry over the unchanged generator model."""
    if mode in EDITED_SURFACE_MODES and mesh is not None:
        return None, preview_source if preview_source is not None else mesh
    return model, mesh

