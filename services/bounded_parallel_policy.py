"""Limit concurrent disk-backed mesh blocks by CPU and live memory capacity."""

from services.performance_constants import (
    GENERATION_BYTES_PER_VOXEL_ESTIMATE, MEMORY_RESERVE_BYTES, MIN_GENERATION_TARGET_VOXELS,
)
from services.performance_runtime import current_performance_settings
from services.system_resources import current_system_resources

MAX_BLOCK_WORKERS = 8
SMALL_BLOCK_MAX_WORKERS = 6
LARGE_PARALLEL_BLOCK_POINTS = 1_000_000
CPUS_PER_BLOCK_WORKER = 4
BLOCK_MEMORY_RATIO = 0.35
MIN_PARALLEL_BLOCK_POINTS = 100_000
# Admission of concurrent large blocks. The Rust block kernels run on about one
# core each (1.3 busy cores with one worker), so admit one worker per two logical
# CPUs, up to 16. Measured on a 27M-point TPMS (32 threads): 8 workers 8.6 s,
# 16 workers 7.8 s (+0.25 GiB peak). Block sizing below keeps the original
# 8-worker ladder so block layouts, and therefore meshes, do not change.
MAX_ADMITTED_BLOCK_WORKERS = 16
CPUS_PER_ADMITTED_BLOCK_WORKER = 2
BLOCK_WORKERS_PROFILE_KEY = "generation_parallel_workers"
# Workers are later admitted against live free RAM; keep a margin below the
# total-RAM sizing so a normally loaded machine still reaches the CPU limit.
PARALLEL_BLOCK_MEMORY_HEADROOM = 0.9
# Fixed block sizes (points) so block layout only changes with the hardware.
PARALLEL_BLOCK_TARGET_STEPS = (2_000_000, 4_000_000, 8_000_000, 16_000_000, 32_000_000)


def parallel_block_point_target(block_point_target: int) -> int:
    """Shrink streamed blocks so the CPU-limited worker count fits the block memory budget.

    The runtime chunk size is sized from the whole cache, so on large-memory machines a
    single block consumed the entire parallel budget and bounded_parallel_workers()
    returned 1 while most CPUs idled. Splitting the grid into smaller blocks lets every
    CPU-limited worker run. Block layout slightly changes where block surfaces are
    cropped, so the size comes from fixed hardware facts (CPU count, total RAM) and a
    fixed ladder of sizes, never from momentary free RAM: the same model yields the same
    blocks and the same mesh on the same machine every time. The target never grows.
    """
    target = int(block_point_target)
    if target <= MIN_GENERATION_TARGET_VOXELS:
        return target
    resources = current_system_resources()
    settings = current_performance_settings()
    cpu_workers = min(
        MAX_BLOCK_WORKERS,
        max(1, min(resources.logical_cpu_count, settings.vtk_threads) // CPUS_PER_BLOCK_WORKER),
    )
    if cpu_workers < 2:
        return target
    usable = max(0, resources.total_memory_bytes - MEMORY_RESERVE_BYTES)
    budget = int(usable * BLOCK_MEMORY_RATIO * PARALLEL_BLOCK_MEMORY_HEADROOM)
    per_worker = budget // (cpu_workers * GENERATION_BYTES_PER_VOXEL_ESTIMATE)
    fitting = [step for step in PARALLEL_BLOCK_TARGET_STEPS if step <= per_worker]
    step = fitting[-1] if fitting else MIN_GENERATION_TARGET_VOXELS
    return min(target, max(MIN_GENERATION_TARGET_VOXELS, step))


def hardware_block_workers() -> int:
    """Admitted large-block workers from fixed hardware facts only (no live RAM)."""
    resources = current_system_resources()
    settings = current_performance_settings()
    cpus = min(resources.logical_cpu_count, settings.vtk_threads)
    return max(1, min(MAX_ADMITTED_BLOCK_WORKERS, cpus // CPUS_PER_ADMITTED_BLOCK_WORKER))


def balanced_block_target(total_points: int, block_point_target: int) -> int:
    """Shrink large blocks until every admitted worker has one, but not below 1M points.

    Measured with 16 workers: an 8M-point TPMS took 2.8 s in five 2M blocks and
    2.3 s in ten 1M blocks; 27M points took 7.3 s at 2M and 8.2 s at 1M. The
    result only depends on the grid and fixed hardware, so block layouts stay
    reproducible on one machine.
    """
    target = int(block_point_target)
    if target <= LARGE_PARALLEL_BLOCK_POINTS:
        return target
    workers = hardware_block_workers()
    desired = -(-int(total_points) // workers)
    return max(LARGE_PARALLEL_BLOCK_POINTS, min(target, desired))


def bounded_parallel_workers(partition_count: int, block_point_target: int) -> int:
    """Return a conservative worker count without increasing block resolution."""
    if partition_count < 2 or block_point_target < MIN_PARALLEL_BLOCK_POINTS:
        return 1
    resources = current_system_resources()
    settings = current_performance_settings()
    cpu_limit = max(1, min(resources.logical_cpu_count, settings.vtk_threads) // CPUS_PER_ADMITTED_BLOCK_WORKER)
    available = max(0, resources.available_memory_bytes - MEMORY_RESERVE_BYTES)
    budget = int(available * BLOCK_MEMORY_RATIO)
    block_bytes = max(1, block_point_target) * GENERATION_BYTES_PER_VOXEL_ESTIMATE
    memory_limit = max(1, budget // block_bytes)
    # Measured small blocks favor six workers; reserve eight for larger blocks.
    work_limit = MAX_ADMITTED_BLOCK_WORKERS if block_point_target >= LARGE_PARALLEL_BLOCK_POINTS else SMALL_BLOCK_MAX_WORKERS
    return max(1, min(partition_count, cpu_limit, memory_limit, work_limit))
