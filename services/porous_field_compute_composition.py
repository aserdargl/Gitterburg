from services.cuda_porous_field_backend import CudaPorousFieldBackend
from services.opencl_porous_field_backend import OpenClPorousFieldBackend
from services.porous_field_backend_selector import PorousFieldBackendSelector
from services.porous_field_compute_service import PorousFieldComputeService


DEFAULT_POROUS_FIELD_COMPUTE_SERVICE = PorousFieldComputeService(
    PorousFieldBackendSelector(
        (CudaPorousFieldBackend(), OpenClPorousFieldBackend())
    )
)

