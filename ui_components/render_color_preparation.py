"""Reuse scalar color rules against an isolated, widget-free owner."""
from types import SimpleNamespace


def prepare_cell_colors(source, region_overlay, sequential_overlay, highlight):
    """Compute identical color arrays on owned geometry using existing rules."""
    from ui_components.render_scalar_mixin import RenderScalarMixin

    owner = RenderScalarMixin()
    owner._region_overlay_for_display = lambda: region_overlay
    owner._sequential_overlay_for_display = lambda: sequential_overlay
    owner.multiple_selection_highlight_enabled, owner.multiple_selected_index = highlight
    colors = {}
    target = SimpleNamespace(ncells=source.n_cells)
    owner._set_direct_cell_rgba_colors = lambda mesh, values: colors.update(value=values)
    if region_overlay is not None:
        owner._apply_region_cell_colors(target)
    elif sequential_overlay is not None:
        owner._apply_sequential_structure_cell_colors(target, source)
    values = colors.get("value")
    if values is None:
        return None
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk
    array = numpy_to_vtk(values, deep=True, array_type=vtk.VTK_UNSIGNED_CHAR)
    array.SetName("ALDScalarRGBA")
    array.SetNumberOfComponents(4)
    return array
