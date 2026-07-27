from __future__ import annotations

from services.compute_backend_constants import (
    COMPUTE_BACKEND_AUTO,
    COMPUTE_BACKEND_PREFERENCE_KEY,
)
from services.tpms_morphology import TPMS_MORPHOLOGY_KEY, TPMS_PHASE_A, TPMS_SOLID_PHASE_KEY
from services.mesh_representation import MESH_REPRESENTATION_KEY
from services.tetra_interior_policy import ADAPTIVE_TETRA_INTERIOR_KEY
from services.lattice_variant_constants import LATTICE_VARIANT_KEY
from browser.api.constants import (
    DEFAULT_BOUNDARY,
    DEFAULT_CENTROIDAL_ITERATIONS,
    DEFAULT_FOAM_SIGMA,
    DEFAULT_POINT_BUDGET,
    DEFAULT_RADIUS,
    DEFAULT_RANDOM_SEED,
    DEFAULT_VORONOI_SEED_COUNT,
    DEFAULT_WEIGHT_SCALE,
)
from browser.api.preview_family import PreviewFamily
from browser.api.preview_request import PreviewRequest


def generation_values(request: PreviewRequest) -> dict[str, float | int | str | bool]:
    """Map a family-aware web request to shared model-engine values."""
    values = _common_values(request)
    values.update(_porous_defaults())
    values.update(_tpms_values(request))
    values.update(request.mode_parameters)
    return values


def generation_mode(request: PreviewRequest, family: PreviewFamily) -> str:
    """Resolve the engine mode without trusting a client-supplied mode."""
    return family.generation_mode(request.structure, request.mode)


def point_budget() -> int:
    """Return the bounded point budget for browser previews."""
    return DEFAULT_POINT_BUDGET


def _common_values(request: PreviewRequest) -> dict[str, float | int | str | bool]:
    return {
        "length": request.length,
        "width": request.width,
        "height": request.height,
        "mesh": request.mesh_size,
        "boundary": DEFAULT_BOUNDARY,
        "radius": DEFAULT_RADIUS,
        "cell": request.cell_size,
        "density": request.density,
        "tpms": request.structure,
        "lattice_family": request.family,
        LATTICE_VARIANT_KEY: request.morphology,
        COMPUTE_BACKEND_PREFERENCE_KEY: COMPUTE_BACKEND_AUTO,
        MESH_REPRESENTATION_KEY: request.mesh_representation,
        ADAPTIVE_TETRA_INTERIOR_KEY: request.adaptive_tetra_interior,
    }


def _tpms_values(request: PreviewRequest) -> dict[str, str]:
    if request.family != "tpms":
        return {}
    return {
        TPMS_MORPHOLOGY_KEY: request.morphology,
        TPMS_SOLID_PHASE_KEY: TPMS_PHASE_A,
    }


def _porous_defaults() -> dict[str, float | int | bool]:
    return {
        "seed_count": DEFAULT_VORONOI_SEED_COUNT,
        "random_seed": DEFAULT_RANDOM_SEED,
        "foam_sigma": DEFAULT_FOAM_SIGMA,
        "weight_scale": DEFAULT_WEIGHT_SCALE,
        "centroidal_iterations": DEFAULT_CENTROIDAL_ITERATIONS,
        "weighted_voronoi": True,
        "centroidal_voronoi": True,
    }
