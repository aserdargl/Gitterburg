from __future__ import annotations

import unittest
from unittest.mock import patch

from services.cpu_parallel_policy import cpu_parallel_workers
from services.performance_runtime import PerformanceSettings


class CpuParallelPolicyTests(unittest.TestCase):
    """Protect the shared memory-aware CPU worker budget."""

    @patch("services.cpu_parallel_policy.current_performance_settings")
    def test_worker_count_respects_hardware_and_memory_limits(self, settings) -> None:
        """Large array jobs must not create nested unbounded workers."""
        settings.return_value = _settings(32)
        self.assertEqual(4, cpu_parallel_workers(2_000_000))

    @patch("services.cpu_parallel_policy.current_performance_settings")
    def test_small_jobs_remain_single_worker(self, settings) -> None:
        """Thread startup must be avoided for small array jobs."""
        settings.return_value = _settings(32)
        self.assertEqual(1, cpu_parallel_workers(50_000))


def _settings(thread_count: int) -> PerformanceSettings:
    return PerformanceSettings("Max", thread_count, 64, 0, "")


if __name__ == "__main__":
    unittest.main()

