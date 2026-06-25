from __future__ import annotations

from services.result import Result
from services.update_clients import ReleaseFeedClientProtocol
from services.update_info import UpdateInfo
from services.update_service import get_latest_update


class GithubUpdateChecker:
    """Checks GitHub releases for available updates."""

    def __init__(self, feed_client: ReleaseFeedClientProtocol | None = None) -> None:
        self._feed_client = feed_client

    def get_latest_update(
        self,
        current_version: str,
        current_sequence: int = 0,
    ) -> Result[UpdateInfo | None]:
        """Return the latest GitHub update if it is newer."""
        return get_latest_update(current_version, current_sequence, feed_client=self._feed_client)
