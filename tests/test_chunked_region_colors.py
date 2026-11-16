"""Region and Fusion coloring stays aligned with disk mesh block offsets."""

from types import SimpleNamespace

import numpy as np
import pyvista as pv
import pytest
from vtk.util.numpy_support import vtk_to_numpy

from ui_components.render_color_preparation import prepare_cell_colors,prepare_chunk_cell_colors


@pytest.mark.parametrize("overlay",[
    {"mode":"regions","regions":[{"start":0,"end":5,"color":"#345678","invisibility":25},
                                   {"start":5,"end":12,"color":"#abcdef"}]},
    {"mode":"Hybrid","axis":"Z","boundaries":[.5],
     "structures":[{"color":"#345678"},{"color":"#abcdef"}]},
])
def test_chunk_colors_match_complete_mesh(overlay):
    source=pv.Cube().triangulate()
    region=overlay if overlay["mode"]=="regions" else None
    sequential=None if region else overlay
    expected=vtk_to_numpy(prepare_cell_colors(source,region,sequential,(True,1)))
    model=SimpleNamespace(overlay_info=overlay)
    for start,stop in ((0,4),(4,9),(9,12)):
        part=source.extract_cells(np.arange(start,stop)).extract_surface(algorithm="dataset_surface")
        actual=prepare_chunk_cell_colors(part,model,start,source.bounds,(True,1))
        np.testing.assert_array_equal(vtk_to_numpy(actual),expected[start:stop])
