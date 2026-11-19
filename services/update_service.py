from __future__ import annotations

from hashlib import file_digest
from pathlib import Path

from services.result import Result
from services.update_clients import UrllibReleaseFeedClient, ReleaseFeedClientProtocol, UpdateClientError
from services.update_info import UpdateInfo
from services.update_installer_cleanup import cleanup_previous_installers
from services.update_installer_writer import installer_target_path
from services.update_release_parser import parse_latest_update
from services.update_service_constants import INSTALLER_DOWNLOAD_TIMEOUT_SECONDS, LATEST_RELEASE_API
from services.update_version import is_newer_version


__all__ = [
    "UpdateInfo",
    "UpdateService",
    "download_installer",
    "get_latest_update",
    "is_newer_version",
]


class UpdateService:
    """Queries and downloads application updates through an injected client."""

    def __init__(self, feed_client: ReleaseFeedClientProtocol) -> None:
        self._feed_client = feed_client

    def get_latest_update(
        self,
        current_version: str,
        current_sequence: int = 0,
        timeout: float = 8.0,
    ) -> Result[UpdateInfo | None]:
        """Return latest update metadata or None when no update is available."""
        try:
            payload = self._feed_client.fetch_latest_release(LATEST_RELEASE_API, timeout=timeout)
        except UpdateClientError as exc:
            return Result.fail(f"Failed to query latest release: {exc}")
        return parse_latest_update(payload, current_version, current_sequence)

    def download_installer(
        self,
        update: UpdateInfo,
        timeout: float = INSTALLER_DOWNLOAD_TIMEOUT_SECONDS,
    ) -> Result[Path]:
        """Download an update installer and return its local path."""
        target_path = installer_target_path(update)
        try:
            path = self._feed_client.download_binary_to_path(update.installer_url, target_path, timeout=timeout)
            if update.installer_sha256:
                with path.open("rb") as installer:
                    digest = file_digest(installer, "sha256").hexdigest()
                if digest != update.installer_sha256:
                    path.unlink(missing_ok=True)
                    return Result.fail("Installer SHA-256 verification failed.")
        except UpdateClientError as exc:
            return Result.fail(f"Failed to download installer: {exc}")
        except OSError as exc:
            return Result.fail(f"Could not read or remove the downloaded installer: {exc}")
        cleanup_previous_installers(path)
        return Result.ok(path)


def get_latest_update(
    current_version: str,
    current_sequence: int = 0,
    *,
    timeout: float = 8.0,
    feed_client: ReleaseFeedClientProtocol | None = None,
) -> Result[UpdateInfo | None]:
    """Return latest update metadata or None when no update is available."""
    client = feed_client or UrllibReleaseFeedClient()
    return UpdateService(client).get_latest_update(current_version, current_sequence, timeout)


def download_installer(
    update: UpdateInfo,
    *,
    timeout: float = INSTALLER_DOWNLOAD_TIMEOUT_SECONDS,
    feed_client: ReleaseFeedClientProtocol | None = None,
) -> Result[Path]:
    """Download an update installer and return its local path."""
    client = feed_client or UrllibReleaseFeedClient()
    return UpdateService(client).download_installer(update, timeout)
