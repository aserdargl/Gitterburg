from __future__ import annotations

import unittest

from services.model_generation_result import _clear_failed_streamed_cache
from services.persistent_streamed_field_store import PERSISTENT_STREAMED_FIELD_STORE
from services.result import Result


class GenerationFailureCleanupTest(unittest.TestCase):
    """Protect retained streamed-field cleanup after failed work."""

    def setUp(self) -> None:
        PERSISTENT_STREAMED_FIELD_STORE.clear()
        PERSISTENT_STREAMED_FIELD_STORE.configure(1024)

    def test_failure_releases_retained_partition_fields(self) -> None:
        """Cancelled and failed generations must not retain large fields."""
        PERSISTENT_STREAMED_FIELD_STORE.put("failed", 0, object(), 128)

        _clear_failed_streamed_cache(Result.fail("cancelled"))

        self.assertEqual(0, PERSISTENT_STREAMED_FIELD_STORE.stored_bytes)

    def test_success_preserves_reusable_partition_fields(self) -> None:
        """Successful requests must keep the existing reuse behavior."""
        PERSISTENT_STREAMED_FIELD_STORE.put("success", 0, object(), 128)

        _clear_failed_streamed_cache(Result.ok(object()))

        self.assertEqual(128, PERSISTENT_STREAMED_FIELD_STORE.stored_bytes)


if __name__ == "__main__":
    unittest.main()
