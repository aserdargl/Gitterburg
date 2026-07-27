from services.fusion_porous_compute_service import FusionPorousComputeService
from services.porous_field_compute_composition import (
    DEFAULT_POROUS_FIELD_COMPUTE_SERVICE,
)


DEFAULT_FUSION_POROUS_COMPUTE_SERVICE = FusionPorousComputeService(
    DEFAULT_POROUS_FIELD_COMPUTE_SERVICE,
)

