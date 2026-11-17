"""Reuse scalar color rules against an isolated, widget-free owner."""
from types import SimpleNamespace


def prepare_chunk_cell_colors(source,model,face_offset,bounds,highlight):
    """Apply region rules to one display block using global coordinates."""
    import numpy as np
    from services.merge_coordinate import build_merge_coordinate
    from services.multiple_design_constants import MULTIPLE_REGION_SUBREGIONS_KEY,MULTIPLE_REGION_FACE_INDICES_KEY
    from ui_components.render_scalar_mixin import _mesh_cell_centers

    overlay=getattr(model,"overlay_info",None)
    if not isinstance(overlay,dict):
        return None
    if overlay.get("mode")=="regions":
        regions=[]
        centers=None
        for original in overlay.get("regions",[]):
            region=dict(original)
            region["start"]=int(region.get("start",0))-face_offset
            region["end"]=int(region.get("end",0))-face_offset
            subregions=[]
            for item in original.get(MULTIPLE_REGION_SUBREGIONS_KEY,[]):
                sub=dict(item)
                indices=np.asarray(item.get(MULTIPLE_REGION_FACE_INDICES_KEY,[]),np.int64)-face_offset
                sub[MULTIPLE_REGION_FACE_INDICES_KEY]=indices[(indices>=0)&(indices<source.n_cells)]
                subregions.append(sub)
            sequential=original.get("sequential_overlay")
            if sequential:
                centers=_mesh_cell_centers(source) if centers is None else centers
                origin=np.asarray(original["sample_origin"])
                coordinate=build_merge_coordinate(str(sequential.get("axis","Z")),
                           *(centers-origin).T,original["sample_lengths"])
                owners=np.searchsorted(np.asarray(sequential.get("boundaries",[]),np.float32),coordinate.values,side="right")
                within=(np.arange(source.n_cells)>=region["start"])&(np.arange(source.n_cells)<region["end"])
                for index,structure in enumerate(sequential.get("structures",[])):
                    subregions.append({"color":structure.get("color",""),
                                       MULTIPLE_REGION_FACE_INDICES_KEY:np.flatnonzero(within&(owners==index))})
            region[MULTIPLE_REGION_SUBREGIONS_KEY]=subregions
            regions.append(region)
        return prepare_cell_colors(source,{**overlay,"regions":regions},None,highlight)
    # Existing sequential and physical-volume rules expect global bounds.
    proxy=SimpleNamespace(points=source.points,faces=source.faces,n_cells=source.n_cells,bounds=bounds)
    return prepare_cell_colors(proxy,None,overlay,highlight)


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
