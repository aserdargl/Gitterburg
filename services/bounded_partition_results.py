"""Yield ordered partition results with a strictly bounded compute queue."""

from collections import deque
from contextlib import nullcontext
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from services.gradient_parallel_policy import gradient_parallel_runtime
from services.model_service_fields import _raise_if_cancelled


def bounded_partition_results(partitions, generate, worker_count, cancel_check, *, native_runtime=True):
    """Compute at most worker_count blocks; drain workers before releasing storage."""
    if worker_count <= 1:
        for partition in partitions:
            _raise_if_cancelled(cancel_check)
            yield partition, generate(partition)
        return
    stopped = Event()

    def evaluate(partition):
        _raise_if_cancelled(lambda: stopped.is_set() or bool(cancel_check and cancel_check()))
        return generate(partition)

    pending = deque()
    remaining = iter(partitions)
    with gradient_parallel_runtime(worker_count) if native_runtime else nullcontext():
        with ThreadPoolExecutor(max_workers=worker_count, thread_name_prefix="mesh-block") as executor:
            try:
                for _ in range(worker_count):
                    partition = next(remaining, None)
                    if partition is not None:
                        pending.append((partition, executor.submit(evaluate, partition)))
                while pending:
                    _raise_if_cancelled(cancel_check)
                    partition, future = pending.popleft()
                    yield partition, future.result()
                    del future
                    _raise_if_cancelled(cancel_check)
                    partition = next(remaining, None)
                    if partition is not None:
                        pending.append((partition, executor.submit(evaluate, partition)))
            finally:
                stopped.set()
                for _partition, future in pending:
                    future.cancel()
