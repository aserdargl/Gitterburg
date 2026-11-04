"""Streamed blocks are sized so every CPU-limited worker fits the block memory budget."""

from types import SimpleNamespace
from unittest.mock import patch

from services.bounded_parallel_policy import bounded_parallel_workers, parallel_block_point_target
from services.performance_constants import BYTES_PER_GIB, MIN_GENERATION_TARGET_VOXELS
from services.system_resources import SystemResources


def _machine(cpus, available_gib, threads=None):
    resources = SystemResources(cpus, 2 * available_gib * BYTES_PER_GIB, int(available_gib * BYTES_PER_GIB))
    settings = SimpleNamespace(vtk_threads=threads or cpus)
    return (
        patch("services.bounded_parallel_policy.current_system_resources", return_value=resources),
        patch("services.bounded_parallel_policy.current_performance_settings", return_value=settings),
    )


def test_large_memory_machine_gets_all_cpu_workers_instead_of_one():
    first, second = _machine(32, 36)
    with first, second:
        assert bounded_parallel_workers(56, 32_000_000) <= 2
        target = parallel_block_point_target(32_000_000)
        assert MIN_GENERATION_TARGET_VOXELS <= target < 32_000_000
        assert bounded_parallel_workers(56, target) == 8


def test_target_never_grows_and_small_targets_are_kept():
    first, second = _machine(32, 36)
    with first, second:
        assert parallel_block_point_target(MIN_GENERATION_TARGET_VOXELS) == MIN_GENERATION_TARGET_VOXELS
        assert parallel_block_point_target(100_000) == 100_000
        assert parallel_block_point_target(3_000_000) == 3_000_000


def test_few_cpus_keep_the_runtime_target():
    first, second = _machine(4, 36)
    with first, second:
        assert parallel_block_point_target(32_000_000) == 32_000_000


def test_low_memory_floors_at_the_runtime_minimum():
    first, second = _machine(32, 3)
    with first, second:
        assert parallel_block_point_target(32_000_000) == MIN_GENERATION_TARGET_VOXELS


def test_target_depends_on_hardware_not_on_momentary_free_ram():
    targets = set()
    for available_gib in (12, 20, 30):
        resources = SystemResources(32, 64 * BYTES_PER_GIB, available_gib * BYTES_PER_GIB)
        with (
            patch("services.bounded_parallel_policy.current_system_resources", return_value=resources),
            patch("services.bounded_parallel_policy.current_performance_settings",
                  return_value=SimpleNamespace(vtk_threads=32)),
        ):
            targets.add(parallel_block_point_target(32_000_000))
    assert targets == {8_000_000}
