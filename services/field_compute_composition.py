from services.cuda_auxetic_backend import CudaAuxeticBackend
from services.cuda_lattice_backend import CudaLatticeBackend
from services.cuda_tpms_backend import CudaTpmsBackend
from services.field_compute_backend_selector import FieldComputeBackendSelector
from services.opencl_auxetic_backend import OpenClAuxeticBackend
from services.opencl_lattice_backend import OpenClLatticeBackend
from services.opencl_tpms_backend import OpenClTpmsBackend


DEFAULT_FIELD_COMPUTE_SELECTOR = FieldComputeBackendSelector(
    (
        CudaTpmsBackend(),
        CudaLatticeBackend(),
        CudaAuxeticBackend(),
        OpenClTpmsBackend(),
        OpenClLatticeBackend(),
        OpenClAuxeticBackend(),
    )
)
