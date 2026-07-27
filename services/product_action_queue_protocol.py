from __future__ import annotations

from typing import Protocol

from services.product_action_queue import ProductAction


class ProductActionQueueProtocol(Protocol):
    """Contract for actions waiting on generated products."""

    def queue(self, cache_key: str, callback: ProductAction) -> None:
        """Queue an action for one product."""
        ...

    def take(self, cache_key: str) -> ProductAction | None:
        """Take the action matching a completed product."""
        ...

    def cancel(self, cache_key: str) -> None:
        """Cancel the action matching a failed product."""
        ...

    def clear(self) -> None:
        """Discard all pending product actions."""
        ...

