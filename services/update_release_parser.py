from __future__ import annotations

from services.result import Result
from services.update_info import UpdateInfo
from services.update_service_constants import SETUP_ASSET_PREFIX
from services.update_version import is_newer_version


def parse_latest_update(payload: dict, current_version: str) -> Result[UpdateInfo | None]:
    """Parse GitHub release metadata into update information."""
    try:
        return _parse_payload(payload, current_version)
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        return Result.fail(f"Invalid GitHub release metadata: {exc}")


def _parse_payload(payload: dict, current_version: str) -> Result[UpdateInfo | None]:
    tag_name = str(payload.get("tag_name") or "")
    release_version = tag_name.lstrip("vV") or str(payload.get("name") or "")
    if not is_newer_version(release_version, current_version):
        return Result.ok(None)
    installer_asset = _find_installer_asset(payload)
    if installer_asset is None:
        return Result.fail("Latest GitHub release does not contain a setup .exe asset.")
    return Result.ok(_build_update_info(payload, tag_name, release_version, installer_asset))


def _find_installer_asset(payload: dict) -> dict | None:
    for asset in payload.get("assets") or []:
        name = str(asset.get("name") or "")
        if name.lower().endswith(".exe") and "setup" in name.lower():
            return asset
    return None


def _build_update_info(
    payload: dict,
    tag_name: str,
    release_version: str,
    installer_asset: dict,
) -> UpdateInfo:
    return UpdateInfo(
        version=release_version,
        tag_name=tag_name,
        page_url=str(payload.get("html_url") or ""),
        installer_url=str(installer_asset.get("browser_download_url") or ""),
        installer_name=str(installer_asset.get("name") or _fallback_name(release_version)),
        release_notes=str(payload.get("body") or ""),
    )


def _fallback_name(release_version: str) -> str:
    return f"V{release_version} {SETUP_ASSET_PREFIX}.exe"

