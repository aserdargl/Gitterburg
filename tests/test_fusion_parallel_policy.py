from __future__ import annotations

import unittest

from services.fusion_parallel_policy import fusion_structure_workers
from services.system_resources import SystemResources


class FusionParallelPolicyTests(unittest.TestCase):
    """Validate bounded Fusion CPU worker selection."""

    def test_medium_field_uses_two_workers_on_capable_hardware(self) -> None:
        """Independent medium fields should use the measured two-worker path."""
        resources = SystemResources(32, 64 * 1024 ** 3, 40 * 1024 ** 3)

        workers = fusion_structure_workers(3, 6_000_000, resources)

        self.assertEqual(2, workers)

    def test_large_field_stays_single_worker(self) -> None:
        """Memory-bandwidth-heavy fields must avoid harmful concurrency."""
        resources = SystemResources(32, 64 * 1024 ** 3, 40 * 1024 ** 3)

        workers = fusion_structure_workers(2, 22_000_000, resources)

        self.assertEqual(1, workers)

    def test_low_memory_stays_single_worker(self) -> None:
        """Worker selection must preserve memory headroom."""
        resources = SystemResources(32, 8 * 1024 ** 3, 512 * 1024 ** 2)

        workers = fusion_structure_workers(2, 6_000_000, resources)

        self.assertEqual(1, workers)


if __name__ == "__main__":
    unittest.main()

