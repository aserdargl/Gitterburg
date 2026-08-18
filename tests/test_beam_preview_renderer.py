from __future__ import annotations

import vtk

from services.beam_preview_builder import build_beam_preview_model
from ui_components.beam_preview_renderer import create_beam_preview_actors


def test_renderer_uses_gpu_glyph_mappers() -> None:
    """Beam Preview actors must instance sources rather than expand a CPU mesh."""
    geometry = build_beam_preview_model(_values(), None).beam_preview_geometry
    beam_actor, node_actor = create_beam_preview_actors(geometry, "#d9d9d9")
    assert isinstance(beam_actor.GetMapper(), vtk.vtkGlyph3DMapper)
    assert isinstance(node_actor.GetMapper(), vtk.vtkGlyph3DMapper)
    assert beam_actor.GetMapper().GetInput().GetNumberOfPoints() == len(geometry.centers)
    assert node_actor.GetMapper().GetInput().GetNumberOfPoints() == len(geometry.nodes)
    assert beam_actor.GetMapper().GetNumberOfClippingPlanes() == 6
    assert node_actor.GetMapper().GetNumberOfClippingPlanes() == 6


def _values() -> dict[str, object]:
    return {
        "length": 6.0, "width": 6.0, "height": 6.0,
        "cell": 2.0, "density": 30.0, "tpms": "BCC",
    }
