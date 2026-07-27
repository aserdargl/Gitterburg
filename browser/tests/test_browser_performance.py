from __future__ import annotations

import unittest

from browser.api.performance_monitor import ApiPerformanceMonitor, RequestPerformance
from browser.tools.benchmark_browser_preview import (
    DEFAULT_MAX_LATENCY_MS,
    DEFAULT_MAX_PAYLOAD_BYTES,
    benchmark_preview,
)


class BrowserPerformanceTest(unittest.TestCase):
    """Protect browser preview latency measurement and slow-request logging."""

    def test_default_preview_stays_within_browser_budgets(self) -> None:
        """A real default preview must not silently regain multi-second latency."""
        result = benchmark_preview()
        total_ms = result.latency_ms + result.serialization_ms
        self.assertLess(total_ms, DEFAULT_MAX_LATENCY_MS)
        self.assertLess(result.payload_bytes, DEFAULT_MAX_PAYLOAD_BYTES)

    def test_monitor_records_only_slow_requests(self) -> None:
        """Fast requests must not create noise in the browser performance log."""
        lines: list[str] = []
        monitor = ApiPerformanceMonitor(lambda: 0.0, lines.append, 250.0)
        monitor.record(_performance(249.0))
        monitor.record(_performance(251.0))
        self.assertEqual(1, len(lines))
        self.assertIn("path=/api/v1/previews", lines[0])
        self.assertIn("bytes=4358765", lines[0])


def _performance(handler_ms: float) -> RequestPerformance:
    return RequestPerformance(
        "/api/v1/previews", 200, handler_ms, 0.0, 0.0, 4_358_765,
    )

