"""Ordered execution of independent Fusion structure evaluations."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial
from time import perf_counter
from typing import Any, Callable

from services.fusion_parallel_policy import fusion_structure_workers


StructureTask = Callable[[dict[str, Any]], tuple[Any, tuple[str, ...]]]


@dataclass(frozen=True)
class FusionStructureBatch:
    """Evaluated Fusion states and measured concurrency metadata."""

    states: tuple[Any, ...]
    backends: tuple[str, ...]
    worker_count: int
    elapsed_seconds: float
    task_seconds: float


def evaluate_fusion_structures(
    structures: list[dict[str, Any]],
    voxel_count: int,
    task: StructureTask,
) -> FusionStructureBatch:
    """Evaluate structures in stable input order with bounded CPU workers."""
    from core.tiled_generation_context import tiled_generation_state

    workers = 1 if tiled_generation_state() is not None else fusion_structure_workers(len(structures), voxel_count)
    started = perf_counter()
    results = _ordered_results(structures, task, workers)
    elapsed = perf_counter() - started
    states = tuple(result[0] for result in results)
    backends = tuple(label for result in results for label in result[1])
    task_seconds = sum(result[2] for result in results)
    return FusionStructureBatch(states, backends, workers, elapsed, task_seconds)


def _ordered_results(structures, task, workers):
    measured = partial(_measured_task, task)
    if workers <= 1:
        return tuple(map(measured, structures))
    with ThreadPoolExecutor(
        max_workers=workers,
        thread_name_prefix="fusion-structure",
    ) as executor:
        return tuple(executor.map(measured, structures))


def _measured_task(task, structure):
    started = perf_counter()
    state, backends = task(structure)
    return state, backends, perf_counter() - started
