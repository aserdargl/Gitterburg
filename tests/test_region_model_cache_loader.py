from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from services.region_model_cache_loader import RegionModelCacheLoader
from services.region_model_cache_loader_constants import REGION_MODEL_CACHE_MANIFEST_FILENAME


class RegionModelCacheLoaderTest(unittest.TestCase):
    """Regression tests for Region Studio region model cache loading."""

    def test_missing_cache_dir_returns_empty_success(self) -> None:
        """No cache directory must not be treated as a failure."""
        result = RegionModelCacheLoader().load(None, "sig")
        self.assertTrue(result.is_success)
        self.assertIsNone(result.value)

    def test_missing_manifest_returns_empty_success(self) -> None:
        """No manifest must not overwrite an existing cache."""
        with tempfile.TemporaryDirectory() as temp_dir:
            result = RegionModelCacheLoader().load(temp_dir, "sig")
        self.assertTrue(result.is_success)
        self.assertIsNone(result.value)

    def test_manifest_loads_existing_region_models(self) -> None:
        """Valid manifest entries with files must be loaded by region name."""
        with tempfile.TemporaryDirectory() as temp_dir:
            cache_dir = Path(temp_dir)
            _write_manifest(cache_dir, [{"name": "R1", "file": "r1.npz"}, {"name": "R2", "file": ""}])
            (cache_dir / "r1.npz").write_text("model", encoding="utf-8")
            result = RegionModelCacheLoader(lambda path: f"loaded:{path.name}").load(cache_dir, "sig")
        self.assertTrue(result.is_success)
        self.assertEqual({"R1": "loaded:r1.npz"}, result.value.cache)
        self.assertEqual("sig", result.value.signature)

    def test_loader_failure_returns_failure_result(self) -> None:
        """Model loading errors must be returned as Result failures."""
        with tempfile.TemporaryDirectory() as temp_dir:
            cache_dir = Path(temp_dir)
            _write_manifest(cache_dir, [{"name": "R1", "file": "r1.npz"}])
            (cache_dir / "r1.npz").write_text("model", encoding="utf-8")
            result = RegionModelCacheLoader(_raise_boom).load(cache_dir, "sig")
        self.assertFalse(result.is_success)
        self.assertIn("boom", result.error)

    def test_region_mixin_delegates_cache_loading(self) -> None:
        """Region Studio mixin must not own manifest parsing."""
        source = Path("ui_components/region_studio_generation_mixin.py").read_text(encoding="utf-8")
        self.assertIn("self.app.region_model_cache_loader.load", source)
        self.assertNotIn("manifest_path.read_text", source)


def _write_manifest(cache_dir: Path, items: list[dict[str, str]]) -> None:
    manifest_path = cache_dir / REGION_MODEL_CACHE_MANIFEST_FILENAME
    manifest_path.write_text(json.dumps(items), encoding="utf-8")


def _raise_boom(_path: Path) -> object:
    raise ValueError("boom")


if __name__ == "__main__":
    unittest.main()
