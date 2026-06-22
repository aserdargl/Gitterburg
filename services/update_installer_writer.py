from __future__ import annotations

import tempfile
from pathlib import Path

from services.result import Result
from services.update_info import UpdateInfo


UPDATE_DOWNLOAD_DIR = "GitterburgUpdates"


def write_installer(update: UpdateInfo, data: bytes) -> Result[Path]:
    """Write installer bytes to the temporary update directory."""
    target_dir = Path(tempfile.gettempdir()) / UPDATE_DOWNLOAD_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / update.installer_name
    target_path.write_bytes(data)
    return Result.ok(target_path)

