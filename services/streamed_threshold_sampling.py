"""Sample block fields for the streamed density threshold, several blocks at a time."""

from __future__ import annotations

from math import prod
from typing import Any, Callable

import numpy as np

from services.bounded_parallel_policy import bounded_parallel_workers
from services.bounded_partition_results import bounded_partition_results


def pooled_partition_samples(
    partitions,
    sample_budget: int,
    field_for: Callable[[Any], tuple[Any, np.ndarray]],
    core_slices_for: Callable[[Any], tuple],
    compute_backend: Any,
    cancel_check: Any,
    on_partition: Callable[[Any], None],
) -> list[np.ndarray]:
    """Return strided valid-voxel samples of evenly spread blocks, in plan order.

    Blocks are evaluated concurrently on the CPU path, but results are pooled in
    the same order as a sequential loop, so the percentile sees exactly the same
    samples. Accelerator backends stay sequential.
    """
    sample_count = min(len(partitions), sample_budget)
    partition_budget = max(1, sample_budget // max(sample_count, 1))
    sampled = [partitions[index * len(partitions) // sample_count] for index in range(sample_count)]

    def sample(partition):
        grid, field = field_for(partition)
        core = core_slices_for(partition)
        valid = field[core][grid.mask[core]]
        if valid.size == 0:
            return None
        stride = max(1, int(np.ceil(valid.size / partition_budget)))
        return valid[::stride].astype(np.float32, copy=True)

    samples: list[np.ndarray] = []
    workers = threshold_sampling_workers(sampled, compute_backend)
    for partition, block_sample in bounded_partition_results(sampled, sample, workers, cancel_check):
        on_partition(partition)
        if block_sample is not None:
            samples.append(block_sample)
    return samples


def threshold_sampling_workers(partitions, compute_backend) -> int:
    """Use the mesh pass's CPU/RAM worker policy; accelerator backends stay sequential."""
    if compute_backend is not None or len(partitions) < 2:
        return 1
    block_points = max(
        prod(int(high) - int(low) for low, high in zip(p.bounds[0::2], p.bounds[1::2]))
        for p in partitions
    )
    return bounded_parallel_workers(len(partitions), block_points)
