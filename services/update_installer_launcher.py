from __future__ import annotations

import os
from pathlib import Path
import subprocess
from services.work_directory import work_directory

from services.result import Result
from services.update_service_constants import UPDATE_DOWNLOAD_DIR
from services.update_service_constants import UPDATE_HELPER_POLL_MILLISECONDS
from services.update_service_constants import UPDATE_HELPER_POWERSHELL
from services.update_service_constants import UPDATE_HELPER_SCRIPT_NAME
from services.update_service_constants import UPDATE_HELPER_WAIT_SECONDS


def launch_installer_after_current_process_exits(installer_path: str) -> Result[None]:
    """Launch the installer through a helper that waits for this process to exit."""
    return launch_installer_after_process_exits(Path(installer_path), os.getpid())


def launch_installer_after_process_exits(installer_path: Path, process_id: int) -> Result[None]:
    """Start a detached helper that waits for a process before running setup."""
    if not installer_path.exists():
        return Result.fail(f"Installer was not found: {installer_path}")
    helper_path = write_update_helper_script(installer_path, process_id)
    try:
        subprocess.Popen(helper_command(helper_path), creationflags=_creation_flags())
    except OSError as exc:
        return Result.fail(f"Could not launch setup helper: {exc}")
    return Result.ok(None)


def write_update_helper_script(installer_path: Path, process_id: int) -> Path:
    """Write the temporary update helper script and return its path."""
    helper_path = update_helper_script_path()
    helper_path.write_text(update_helper_script(installer_path, process_id), encoding="utf-8")
    return helper_path


def update_helper_script(installer_path: Path, process_id: int) -> str:
    """Build the PowerShell helper script body."""
    installer = powershell_literal(str(installer_path))
    workdir = powershell_literal(str(installer_path.parent))
    return "\n".join([
        "$ErrorActionPreference = 'Stop'",
        f"$deadline = (Get-Date).AddSeconds({UPDATE_HELPER_WAIT_SECONDS})",
        f"$parentPid = {max(0, int(process_id))}",
        f"while ((Get-Date) -lt $deadline -and (Get-Process -Id $parentPid -ErrorAction SilentlyContinue)) {{ Start-Sleep -Milliseconds {UPDATE_HELPER_POLL_MILLISECONDS} }}",
        f"Start-Process -FilePath {installer} -WorkingDirectory {workdir}",
        "",
    ])


def update_helper_script_path() -> Path:
    """Return the temporary helper script path."""
    target_dir = work_directory() / UPDATE_DOWNLOAD_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    return target_dir / UPDATE_HELPER_SCRIPT_NAME


def helper_command(helper_path: Path) -> list[str]:
    """Return the detached PowerShell command used to run the helper."""
    return [
        UPDATE_HELPER_POWERSHELL,
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-WindowStyle",
        "Hidden",
        "-File",
        str(helper_path),
    ]


def powershell_literal(value: str) -> str:
    """Return a single-quoted PowerShell string literal."""
    return f"'{value.replace(chr(39), chr(39) + chr(39))}'"


def _creation_flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)
