"""Constants shared by exact tetrahedral-volume generation."""

VOLUME_MESH_BACKEND_ATTRIBUTE = "_gitterburg_volume_mesh_profile"
VOLUME_MESH_BACKEND_PROFILE_KEY = "volume_mesh_backend"
VOLUME_MESH_CELLS_PROFILE_KEY = "volume_mesh_cells"
VOLUME_MESH_ESTIMATED_MAX_CELLS_PROFILE_KEY = "volume_mesh_estimated_max_cells"
VOLUME_MESH_ESTIMATED_CONNECTIVITY_MIB_PROFILE_KEY = (
    "volume_mesh_estimated_connectivity_mib"
)
VOLUME_MESH_SECONDS_PROFILE_KEY = "volume_mesh_seconds"
VOLUME_MESH_VOXELS_PROFILE_KEY = "volume_mesh_voxels"
VOLUME_MESH_WORKERS_PROFILE_KEY = "volume_mesh_workers"

CPU_DIRECT_VOLUME_BACKEND = "CPU direct volume clip"
CPU_PARALLEL_VOLUME_BACKEND = "CPU multicore volume clip"
VOLUME_MESH_PROGRESS_STAGE = "volume mesh generation"
VOLUME_MESH_PROGRESS_START = 94
VOLUME_MESH_PROGRESS_SPAN = 5

TETRAHEDRA_PER_VOXEL_UPPER_BOUND = 6
VTK_ID_BYTES = 8
VTK_CELL_OFFSET_COUNT = 1
VTK_TETRA_POINT_COUNT = 4
VTK_CELL_TYPE_BYTES = 1
BYTES_PER_MIB = 1024 ** 2
