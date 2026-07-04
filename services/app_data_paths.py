from __future__ import annotations

import os
from shutil import copy2
from pathlib import Path

from services.app_data_path_constants import (
    APP_DATA_DIRECTORY_ENV_VAR,
    APP_DATA_FALLBACK_FOLDER_NAME,
    APP_DATA_FOLDER_NAME,
    LEGACY_QT_DEFAULT_APP_FOLDER_NAME,
    WINDOWS_ROAMING_APP_DATA_ENV_VAR,
)


def app_data_dir(*, create: bool = True) -> Path:
    """Return the central writable Gitterburg app-data directory."""
    configured = os.environ.get(APP_DATA_DIRECTORY_ENV_VAR)
    directory = Path(configured).expanduser() if configured else _platform_app_data_dir()
    if create:
        directory.mkdir(parents=True, exist_ok=True)
    return directory


def app_data_file(file_name: str, *, create_parent: bool = True) -> Path:
    """Return a file path inside the central Gitterburg app-data directory."""
    target = app_data_dir(create=create_parent) / file_name
    if create_parent and not target.exists():
        _copy_existing_legacy_file(file_name, target)
    return target


def _platform_app_data_dir() -> Path:
    if os.name == "nt":
        return _windows_app_data_dir()
    return Path.home() / APP_DATA_FALLBACK_FOLDER_NAME


def _windows_app_data_dir() -> Path:
    roaming = _windows_roaming_root()
    if roaming:
        return roaming / APP_DATA_FOLDER_NAME
    return Path.home() / APP_DATA_FALLBACK_FOLDER_NAME


def _copy_existing_legacy_file(file_name: str, target: Path) -> None:
    for candidate in _legacy_file_candidates(file_name):
        if candidate != target and candidate.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            copy2(candidate, target)
            return


def _legacy_file_candidates(file_name: str) -> tuple[Path, ...]:
    home_fallback = Path.home() / APP_DATA_FALLBACK_FOLDER_NAME / file_name
    roaming = _windows_roaming_root()
    if roaming is None:
        return (home_fallback,)
    return (
        roaming / file_name,
        roaming / LEGACY_QT_DEFAULT_APP_FOLDER_NAME / file_name,
        home_fallback,
    )


def _windows_roaming_root() -> Path | None:
    roaming = os.environ.get(WINDOWS_ROAMING_APP_DATA_ENV_VAR)
    return Path(roaming) if roaming else None
