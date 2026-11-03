from __future__ import annotations

from json import JSONDecodeError
import json
from pathlib import Path
import urllib.error
import urllib.request

from typing import Protocol

from branding import active_brand
from services.update_service_constants import INSTALLER_DOWNLOAD_CHUNK_SIZE
from services.update_service_constants import PARTIAL_DOWNLOAD_SUFFIX
from services.work_directory import disk_write_guard


class UpdateClientError(RuntimeError):
    """Raised when update feed operations cannot be completed."""


class ReleaseFeedClientProtocol(Protocol):
    """Protocol for retrieving release metadata and binary payloads."""

    def fetch_latest_release(self, url: str, timeout: float) -> dict:
        """Fetch the latest release payload as a decoded JSON dictionary."""
        ...

    def download_binary_to_path(self, url: str, target_path: Path, timeout: float) -> Path:
        """Download binary content directly to a local file."""
        ...


class UrllibReleaseFeedClient(ReleaseFeedClientProtocol):
    """Default urllib-based release feed client."""

    def __init__(
        self,
        request_factory=urllib.request.Request,
        urlopen=urllib.request.urlopen,
    ) -> None:
        self._request_factory = request_factory
        self._urlopen = urlopen

    def _request_headers(self) -> dict[str, str]:
        return {
            "Accept": "application/vnd.github+json",
            "User-Agent": f"{active_brand().display_name}-Updater",
        }

    def _read_bytes(self, url: str, timeout: float) -> bytes:
        request = self._request_factory(url, headers=self._request_headers())
        with self._urlopen(request, timeout=timeout) as response:
            return response.read()

    def _stream_to_path(self, url: str, target_path: Path, timeout: float) -> Path:
        partial_path = target_path.with_name(f"{target_path.name}{PARTIAL_DOWNLOAD_SUFFIX}")
        request = self._request_factory(url, headers=self._request_headers())
        try:
            with self._urlopen(request, timeout=timeout) as response:
                with partial_path.open("wb") as output:
                    while chunk := response.read(INSTALLER_DOWNLOAD_CHUNK_SIZE):
                        with disk_write_guard(partial_path.parent, len(chunk)):
                            output.write(chunk)
        except OSError:
            partial_path.unlink(missing_ok=True)
            raise
        partial_path.replace(target_path)
        return target_path

    def fetch_latest_release(self, url: str, timeout: float) -> dict:
        try:
            payload = self._read_bytes(url, timeout)
            return json.loads(payload.decode("utf-8"))
        except JSONDecodeError as exc:
            raise UpdateClientError(f"Could not decode release metadata JSON: {exc}") from exc
        except urllib.error.URLError as exc:
            raise UpdateClientError(f"Failed to fetch release metadata: {exc}") from exc
        except TimeoutError as exc:
            raise UpdateClientError(f"Release metadata request timed out: {exc}") from exc
        except OSError as exc:
            raise UpdateClientError(f"Release metadata request failed: {exc}") from exc

    def download_binary_to_path(self, url: str, target_path: Path, timeout: float) -> Path:
        """Download binary content directly to a local file."""
        try:
            return self._stream_to_path(url, target_path, timeout)
        except urllib.error.URLError as exc:
            raise UpdateClientError(f"Failed to download update binary: {exc}") from exc
        except TimeoutError as exc:
            raise UpdateClientError(f"Update binary download timed out: {exc}") from exc
        except OSError as exc:
            raise UpdateClientError(f"Update binary download failed: {exc}") from exc
