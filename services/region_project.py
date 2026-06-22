from __future__ import annotations

import logging


from services.advanced_porous_generators import ADVANCED_POROUS_MODES
from services.region_project_domain import (
    DEFAULT_STRUCTURE_BY_FAMILY,
    RegionProject,
    RegionRecipe,
    SOLIDWORKS_BOUNDARY_PADDING_MM,
    TransitionRecipe,
)
from services.region_project_repository import (
    load_region_project,
    region_project_from_dict,
    region_project_to_dict,
    save_region_project,
)

_log = logging.getLogger(__name__)

POROUS_MODE_BY_STRUCTURE = {
    "Voronoi Cell": "Voronoi Cell",
    "Advanced Voronoi": "Advanced Voronoi",
    "Stochastic Foam": "Stochastic Foam",
    **{mode: mode for mode in ADVANCED_POROUS_MODES},
}


from services.region_project_mesh import *
from services.region_project_generation import *
from services.region_project_fields import *
