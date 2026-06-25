from __future__ import annotations

from typing import Protocol

from services.update_info import UpdateInfo
from services.result import Result


class UpdateCheckerProtocol(Protocol):
    """Checks whether an application update is available."""

    def get_latest_update(
        self,
        current_version: str,
        current_sequence: int = 0,
    ) -> Result[UpdateInfo | None]:
        """Return a result envelope with update metadata or None."""
        ...
