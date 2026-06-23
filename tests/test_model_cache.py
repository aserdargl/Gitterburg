from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import unittest

import numpy as np

from services.model_cache import ModelCache


@dataclass(frozen=True)
class NamedPath:
    """Small test double for imported geometry payloads."""

    path: str
    name: str


class ModelCacheTest(unittest.TestCase):
    """Regression tests for the generated model cache service."""

    def test_cache_key_ignores_inline_imported_geometry_object(self) -> None:
        """Inline geometry objects must not destabilize the request key."""
        cache = ModelCache()
        geometry = NamedPath("shape.stl", "Shape")
        values = {"mesh": 20, "array": np.array([1, 2]), "imported_geometry": object()}

        key_with_inline = cache.build_key("Normal", values, 20, geometry)
        key_without_inline = cache.build_key("Normal", values | {"imported_geometry": object()}, 20, geometry)

        self.assertEqual(key_with_inline, key_without_inline)

    def test_cache_keeps_only_configured_number_of_models(self) -> None:
        """The oldest cached model must be removed when the limit is exceeded."""
        cache = ModelCache(limit=2)
        cache.store("first", object())
        expected = object()
        cache.store("second", expected)
        cache.store("third", object())

        self.assertIsNone(cache.get("first"))
        self.assertIs(cache.get("second"), expected)

    def test_cache_limit_update_trims_old_models(self) -> None:
        """Runtime performance profiles must be able to shrink model cache usage."""
        cache = ModelCache(limit=3)
        cache.store("first", object())
        cache.store("second", object())
        cache.store("third", object())

        cache.set_limit(1)

        self.assertIsNone(cache.get("first"))
        self.assertIsNone(cache.get("second"))
        self.assertIsNotNone(cache.get("third"))

    def test_main_window_does_not_own_cache_key_construction(self) -> None:
        """The old inline cache builder must not return to the UI mixin."""
        mixin_source = Path("ui_components/main_window_generation_mixin.py").read_text(encoding="utf-8")
        composition_source = Path("main_ui.py").read_text(encoding="utf-8")

        self.assertNotIn("def _cacheable_values", mixin_source)
        self.assertNotIn("def _build_model_cache_key", mixin_source)
        self.assertNotIn("hashlib.sha1", mixin_source)
        self.assertNotIn("self.model_cache.build_key", mixin_source)
        self.assertIn("GenerationRequestBuilder(model_cache.build_key)", composition_source)

    def test_generation_request_syncs_cache_limit_from_performance_profile(self) -> None:
        """Request preparation must keep cache capacity tied to the performance profile."""
        mixin_source = Path("ui_components/main_window_generation_mixin.py").read_text(encoding="utf-8")

        self.assertIn("settings_for_profile(self.performance_profile).cache_limit", mixin_source)
        self.assertIn("cache.set_limit(", mixin_source)


if __name__ == "__main__":
    unittest.main()
