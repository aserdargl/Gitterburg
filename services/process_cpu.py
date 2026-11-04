"""Effective CPU cores the application process is using, sampled over wall time."""

from __future__ import annotations

import os
from time import perf_counter, process_time
from typing import Callable


def logical_cpu_count() -> int:
    """Return the number of logical CPUs (at least 1)."""
    return max(1, int(os.cpu_count() or 1))


class CpuUsageSampler:
    """Measure busy cores as process CPU time divided by elapsed wall time.

    process_time() sums user and kernel time of every thread in the process,
    so 4.0 means "on average four logical CPUs were fully busy" since the
    previous sample; it is what the work actually got, not what was requested.
    """

    def __init__(
        self,
        cpu_clock: Callable[[], float] = process_time,
        wall_clock: Callable[[], float] = perf_counter,
        cpu_count: int | None = None,
    ):
        self._cpu_clock = cpu_clock
        self._wall_clock = wall_clock
        self.cpu_count = cpu_count or logical_cpu_count()
        self._last_cpu = self._start_cpu = cpu_clock()
        self._last_wall = self._start_wall = wall_clock()
        self.cores = 0.0

    def sample(self) -> float:
        """Return busy cores since the previous sample, clamped to the CPU count."""
        cpu, wall = self._cpu_clock(), self._wall_clock()
        elapsed = wall - self._last_wall
        if elapsed > 0:
            busy = (cpu - self._last_cpu) / elapsed
            self.cores = min(max(busy, 0.0), float(self.cpu_count))
        self._last_cpu, self._last_wall = cpu, wall
        return self.cores

    def average(self) -> float:
        """Return busy cores averaged over the sampler's whole lifetime."""
        elapsed = self._wall_clock() - self._start_wall
        if elapsed <= 0:
            return 0.0
        busy = (self._cpu_clock() - self._start_cpu) / elapsed
        return min(max(busy, 0.0), float(self.cpu_count))
