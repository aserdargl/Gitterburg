from __future__ import annotations

from services.work_directory import work_directory
from pathlib import Path

from services.update_info import UpdateInfo
from services.update_service_constants import UPDATE_DOWNLOAD_DIR


def installer_target_path(update: UpdateInfo) -> Path:
    """Return the local installer path for update downloads."""
    target_dir = work_directory() / UPDATE_DOWNLOAD_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    return target_dir / update.installer_name
