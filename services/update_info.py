from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class UpdateInfo:
    """Release update metadata shown and downloaded by the updater."""

    version: str
    tag_name: str
    page_url: str
    installer_url: str
    installer_name: str
    release_notes: str = ""
    update_sequence: int = 0
    installer_sha256: str = ""

