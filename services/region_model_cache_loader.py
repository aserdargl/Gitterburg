from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from services.model_entities import GeneratedModel
from services.region_model_cache_loader_constants import REGION_MODEL_CACHE_MANIFEST_FILENAME
from services.result import Result

ModelLoader = Callable[[Path], GeneratedModel]


def _load_generated_model(path: Path) -> GeneratedModel:
    from services.generated_model_npz import load_generated_model_npz

    return load_generated_model_npz(path)


@dataclass(frozen=True)
class RegionModelCacheLoad:
    """Loaded Region Studio region-model cache payload."""

    cache: dict[str, GeneratedModel]
    signature: str | None


class RegionModelCacheLoader:
    """Loads Region Studio per-region model caches from a manifest."""

    def __init__(self, load_model: ModelLoader = _load_generated_model) -> None:
        self._load_model = load_model

    def load(self, cache_dir: str | Path | None, signature: str | None) -> Result[RegionModelCacheLoad | None]:
        """Load a region model cache if a manifest is available."""
        if cache_dir is None:
            return Result.ok(None)
        manifest_path = Path(cache_dir) / REGION_MODEL_CACHE_MANIFEST_FILENAME
        if not manifest_path.exists():
            return Result.ok(None)
        try:
            return Result.ok(self._cache_from_manifest(manifest_path, signature))
        except Exception as exc:
            return Result.fail(str(exc))

    def _cache_from_manifest(self, manifest_path: Path, signature: str | None) -> RegionModelCacheLoad | None:
        cache = self._load_cache_items(manifest_path.parent, self._manifest_items(manifest_path))
        if not cache:
            return None
        return RegionModelCacheLoad(cache, signature)

    def _manifest_items(self, manifest_path: Path) -> list[dict[str, Any]]:
        items = json.loads(manifest_path.read_text(encoding="utf-8"))
        return items if isinstance(items, list) else []

    def _load_cache_items(self, cache_dir: Path, manifest: list[dict[str, Any]]) -> dict[str, GeneratedModel]:
        cache: dict[str, GeneratedModel] = {}
        for item in manifest:
            self._load_cache_item(cache_dir, item, cache)
        return cache

    def _load_cache_item(self, cache_dir: Path, item: dict[str, Any], cache: dict[str, GeneratedModel]) -> None:
        name = str(item.get("name", ""))
        file_name = str(item.get("file", ""))
        if not name or not file_name:
            return
        model_path = cache_dir / file_name
        if model_path.exists():
            cache[name] = self._load_model(model_path)
