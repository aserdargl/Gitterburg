from __future__ import annotations

import unittest

from services.product_action_queue import ProductActionQueue


class ProductActionQueueTest(unittest.TestCase):
    """Protect export actions waiting for exact Generate output."""

    def test_preview_key_cannot_release_exact_product_action(self) -> None:
        """A visual-preview completion must never release an export."""
        calls: list[str] = []
        queue = ProductActionQueue()
        queue.queue("exact", lambda: calls.append("export"))

        self.assertIsNone(queue.take("preview"))
        self.assertEqual([], calls)
        queue.take("exact")()
        self.assertEqual(["export"], calls)

    def test_failed_product_cannot_export_a_stale_preview(self) -> None:
        """Failure must remove the queued action instead of using old geometry."""
        queue = ProductActionQueue()
        queue.queue("exact", lambda: None)

        queue.cancel("exact")

        self.assertIsNone(queue.take("exact"))


if __name__ == "__main__":
    unittest.main()

