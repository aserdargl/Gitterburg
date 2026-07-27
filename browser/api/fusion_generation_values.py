from __future__ import annotations

from dataclasses import replace

from browser.api.constants import FUSION_MODE
from browser.api.fusion_preview_request import FusionPreviewRequest
from browser.api.preview_generation_values import generation_values


def fusion_generation_values(request: FusionPreviewRequest, merge_method_key: str) -> dict[str, object]:
    """Map a browser Fusion request to shared model-engine values."""
    values = generation_values(request.primary)
    values.update({
        "tpms": FUSION_MODE,
        "lattice_family": "fusion",
        "fusion_axis": request.axis,
        "merge_axis": request.axis,
        "structures": _structures(request),
        "merge_regions": [{"method": merge_method_key, "boundary_position": 0.5}],
    })
    return values


def _structures(request: FusionPreviewRequest) -> list[dict[str, object]]:
    secondary = replace(
        request.primary,
        family=request.secondary_family,
        structure=request.secondary_structure,
        morphology=request.secondary_morphology,
        density=request.secondary_density,
    )
    return [_structure(request.primary), _structure(secondary)]


def _structure(request) -> dict[str, object]:
    values = generation_values(request)
    return {
        **values,
        "name": request.structure,
        "family": request.family,
        "tpms": request.structure,
        "cell": request.cell_size,
        "density": request.density,
    }
