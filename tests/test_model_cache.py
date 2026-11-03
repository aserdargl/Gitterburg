from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
import unittest

import numpy as np

from services.model_cache import ModelCache


@dataclass(frozen=True)
class NamedPath:
    """Small test double for imported geometry payloads."""

    path: str
    name: str


def _array_model(size: int):
    """Return a model double retaining a NumPy payload."""
    return SimpleNamespace(values=np.zeros(size, dtype=np.float32))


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

    def test_preview_cache_uses_bytes_without_evicting_generate(self) -> None:
        """Preview byte pressure must evict Preview entries before Generate."""
        cache = ModelCache(limit=5)
        generated = object()
        cache.store("generate", generated)
        cache.store_preview("preview-one", _array_model(16), 80)
        cache.store_preview("preview-two", _array_model(16), 80)

        self.assertIs(cache.get("generate"), generated)
        self.assertIsNone(cache.get("preview-one"))
        self.assertIsNotNone(cache.get("preview-two"))

    def test_oversized_preview_is_not_retained(self) -> None:
        """A Preview larger than its byte budget must not return from cache."""
        cache = ModelCache()
        cache.store_preview("preview", _array_model(32), 16)
        self.assertIsNone(cache.get("preview"))

    def test_main_window_does_not_own_cache_key_construction(self) -> None:
        from application_composition import build_default_main_window_dependencies
        from unittest.mock import Mock

        deps = build_default_main_window_dependencies(Mock(), Mock(), Mock())
        self.assertIs(deps.generation.model_cache, deps.generation.generation_request_builder._build_cache_key.__self__)

    def test_generation_request_syncs_cache_limit_from_performance_profile(self) -> None:
        from ui_components.main_window_generation_mixin import MainWindowGenerationMixin
        from services.performance_runtime import settings_for_profile
        from unittest.mock import Mock

        host = MainWindowGenerationMixin()
        host.model_cache = Mock()
        host.performance_profile = "balanced"
        settings = settings_for_profile(host.performance_profile)
        from unittest.mock import patch
        with patch("ui_components.main_window_generation_mixin.settings_for_profile", return_value=settings) as resolve:
            host._sync_model_cache_limit()
        resolve.assert_called_once_with(host.performance_profile)
        host.model_cache.set_limit.assert_called_once_with(settings.cache_limit)
        host.model_cache.set_byte_limit.assert_called_once_with(settings.cache_byte_limit)


if __name__ == "__main__":
    unittest.main()
