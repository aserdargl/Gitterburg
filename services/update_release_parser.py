from __future__ import annotations

import json
import re

from services.result import Result
from services.update_info import UpdateInfo
from services.update_version import is_newer_version
from setup_release_version import installer_basename


def parse_latest_update(
    payload: dict,
    current_version: str,
    current_sequence: int = 0,
) -> Result[UpdateInfo | None]:
    """Parse GitHub release metadata into update information."""
    try:
        return _parse_payload(payload, current_version, current_sequence)
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        return Result.fail(f"Invalid GitHub release metadata: {exc}")


def _parse_payload(payload: dict, current_version: str, current_sequence: int) -> Result[UpdateInfo | None]:
    tag_name = str(payload.get("tag_name") or "")
    release_version = tag_name.lstrip("vV") or str(payload.get("name") or "")
    label_match = re.search(r'^releaseLabel:\s*(".*")\s*$', str(payload.get("body") or ""), re.MULTILINE)
    if label_match:
        label = json.loads(label_match.group(1))
        if isinstance(label, str) and label.strip() and all(char.isprintable() for char in label):
            release_version = label
    update_sequence = parse_update_sequence(payload)
    if not is_update_available(release_version, current_version, update_sequence, current_sequence):
        return Result.ok(None)
    installer_asset = _find_installer_asset(payload)
    if installer_asset is None:
        return Result.fail("Latest GitHub release does not contain a setup .exe asset.")
    return Result.ok(_build_update_info(payload, tag_name, release_version, installer_asset, update_sequence))


def is_update_available(
    release_version: str,
    current_version: str,
    update_sequence: int,
    current_sequence: int,
) -> bool:
    """Return whether release metadata represents a newer setup."""
    if update_sequence or current_sequence:
        return update_sequence > current_sequence
    return is_newer_version(release_version, current_version)


def parse_update_sequence(payload: dict) -> int:
    """Read updateSequence metadata from GitHub release notes."""
    text = str(payload.get("body") or "")
    match = re.search(r"updateSequence\s*:\s*(\d+)", text, re.IGNORECASE)
    return int(match.group(1)) if match else 0


def _find_installer_asset(payload: dict) -> dict | None:
    for asset in payload.get("assets") or []:
        name = str(asset.get("name") or "")
        if name.lower().endswith(".exe") and ("setup" in name.lower() or name.lower().endswith(" gitterburg.exe")):
            return asset
    return None


def _build_update_info(
    payload: dict,
    tag_name: str,
    release_version: str,
    installer_asset: dict,
    update_sequence: int,
) -> UpdateInfo:
    return UpdateInfo(
        version=release_version,
        tag_name=tag_name,
        page_url=str(payload.get("html_url") or ""),
        installer_url=str(installer_asset.get("browser_download_url") or ""),
        installer_name=str(installer_asset.get("name") or _fallback_name(release_version)),
        release_notes=str(payload.get("body") or ""),
        update_sequence=update_sequence,
    )


def _fallback_name(release_version: str) -> str:
    return f"{installer_basename(release_version)}.exe"

