from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

ProductAction = Callable[[], None]
REGION_PRODUCT_CACHE_KEY = "region-studio-product"


@dataclass(frozen=True)
class PendingProductAction:
    """Describe an action waiting for one exact generated product."""

    cache_key: str
    callback: ProductAction


class ProductActionQueue:
    """Hold one UI action until its exact product is generated."""

    def __init__(self) -> None:
        self._pending: PendingProductAction | None = None

    def queue(self, cache_key: str, callback: ProductAction) -> None:
        """Replace the pending action with the latest product request."""
        self._pending = PendingProductAction(cache_key, callback)

    def take(self, cache_key: str) -> ProductAction | None:
        """Return and clear the action matching the completed product."""
        if self._pending is None or self._pending.cache_key != cache_key:
            return None
        callback = self._pending.callback
        self._pending = None
        return callback

    def cancel(self, cache_key: str) -> None:
        """Clear the pending action when its product generation fails."""
        if self._pending is not None and self._pending.cache_key == cache_key:
            self._pending = None

    def clear(self) -> None:
        """Discard every pending product action."""
        self._pending = None
