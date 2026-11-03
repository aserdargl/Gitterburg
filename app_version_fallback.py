"""Shared runtime version, including source and PyInstaller fallback support."""

from pathlib import Path


def read_app_version() -> tuple[str, int]:
    """Use generated metadata, or the adjacent bundled version file."""
    try:
        from app_version import APP_UPDATE_SEQUENCE, APP_VERSION
    except ModuleNotFoundError as error:
        if error.name != "app_version":
            raise
        return Path(__file__).with_name("version.txt").read_text(encoding="utf-8").strip(), 0
    return APP_VERSION, APP_UPDATE_SEQUENCE


APP_VERSION, APP_UPDATE_SEQUENCE = read_app_version()
