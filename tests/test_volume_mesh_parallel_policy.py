from __future__ import annotations

from services.system_resources import SystemResources
from services.volume_mesh_parallel_policy import volume_mesh_worker_count


def test_large_volume_uses_bounded_multicore_workers() -> None:
    """Large signed fields must use bounded CPU process parallelism."""
    resources = SystemResources(32, 64 * 1024 ** 3, 48 * 1024 ** 3)

    assert volume_mesh_worker_count((300, 300, 300), resources) == 4


def test_small_volume_avoids_process_overhead() -> None:
    """Small regression meshes must remain on the direct process."""
    resources = SystemResources(32, 64 * 1024 ** 3, 48 * 1024 ** 3)

    assert volume_mesh_worker_count((28, 28, 28), resources) == 1


def test_low_memory_falls_back_to_one_worker() -> None:
    """Multicore volume generation must retain a memory-safe fallback."""
    resources = SystemResources(32, 16 * 1024 ** 3, 4 * 1024 ** 3)

    assert volume_mesh_worker_count((300, 300, 300), resources) == 1

