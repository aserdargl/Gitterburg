"""Transactional replacement and privileged update task registration for setup."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
from services.work_directory import installation_transaction_directory, disk_write_guard

UPDATE_TASK_NAME = "Gitterburg Automatic Update"
UPDATE_SCRIPT_NAME = "gitterburg_auto_update.ps1"
UPDATE_STATE_NAME = "update_state.json"
APPLICATION_FILES = ("Gitterburg.exe", "_internal")


def require_application_stopped(target: Path) -> None:
    """Check for a running copy of this installation before unpacking setup."""
    executable = target / APPLICATION_FILES[0]
    if os.name != "nt" or not executable.is_file():
        return
    running = subprocess.run([
        "powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
        "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
        "ConvertTo-Json -Compress -InputObject @(Get-Process -Name Gitterburg "
        "-ErrorAction SilentlyContinue | Select-Object Id,Path)",
    ], check=True, capture_output=True, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW)
    executable = executable.resolve()
    process_ids = ", ".join(
        str(process["Id"]) for process in json.loads(running.stdout)
        if process["Path"] and Path(process["Path"]).resolve() == executable
    )
    if process_ids:
        raise RuntimeError(
            f"Gitterburg is still running (PID {process_ids}). Close Gitterburg and try again. "
            "If no window is visible, check the Details tab in Task Manager for Gitterburg.exe."
        )


def replace_application(source: Path, target: Path, *, allow_repair: bool = False) -> None:
    """Replace application files and any bundled updater, rolling back on failure."""
    if not (source / APPLICATION_FILES[0]).is_file() or not (source / APPLICATION_FILES[1]).is_dir():
        raise ValueError("The update payload is incomplete.")
    if allow_repair:
        target.mkdir(parents=True, exist_ok=True)
    elif not (target / APPLICATION_FILES[0]).is_file():
        raise ValueError("An existing Gitterburg installation is required.")
    workspace = installation_transaction_directory(target.parent)
    backup = workspace / "backup"
    try:
        staged = workspace / "staged"
        required_bytes = sum(path.stat().st_size for path in source.rglob("*") if path.is_file())
        with disk_write_guard(workspace, required_bytes):
            shutil.copytree(source, staged)
        backup.mkdir()
        _replace_files(staged, target, backup)
    except (OSError, subprocess.SubprocessError):
        # Never remove the last good copy if rollback itself was blocked.
        if backup.exists() and any(backup.iterdir()):
            raise
        shutil.rmtree(workspace, onexc=_retry_readonly_removal)
        raise
    else:
        shutil.rmtree(workspace, onexc=_retry_readonly_removal)


def _replace_files(staged: Path, target: Path, backup: Path) -> None:
    saved: list[str] = []
    installed: list[str] = []
    # Move the runtime aside first so a locked extension leaves the executable in place.
    files = tuple(reversed(APPLICATION_FILES))
    if (staged / UPDATE_SCRIPT_NAME).is_file():
        files += (UPDATE_SCRIPT_NAME,)
    try:
        for name in files:
            existing = target / name
            if existing.exists():
                existing.rename(backup / name)
                saved.append(name)
        for name in files:
            existing = target / name
            (staged / name).rename(existing)
            installed.append(name)
            if os.name == "nt":
                _inherit_installation_permissions(existing)
    except (OSError, subprocess.SubprocessError):
        for name in reversed(installed):
            _remove_path(target / name)
        for name in reversed(saved):
            (backup / name).rename(target / name)
        raise


def _remove_path(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path, onexc=_retry_readonly_removal)
    else:
        try:
            path.unlink(missing_ok=True)
        except PermissionError as error:
            _retry_readonly_removal(os.unlink, path, error)


def _retry_readonly_removal(remove, path, error) -> None:
    if not isinstance(error, PermissionError):
        raise error
    mode = os.stat(path).st_mode
    if mode & stat.S_IWRITE:
        raise error
    os.chmod(path, mode | stat.S_IWRITE)
    remove(path)


def _inherit_installation_permissions(path: Path) -> None:
    """Discard staging ACLs so installed files inherit the destination access."""
    subprocess.run(["icacls.exe", str(path), "/reset", "/T", "/Q"],
                   check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)


def register_update_task(target: Path, script_source: Path) -> bool:
    """Register an hourly elevated task only for a protected installation."""
    if not is_protected_installation(target):
        return False
    if any(path.is_symlink() or path.is_junction() for path in target.rglob("*")):
        raise ValueError("The protected installation must not contain redirected paths.")
    script = target / UPDATE_SCRIPT_NAME
    shutil.copy2(script_source, script)
    # TAKEOWN enables the ownership privilege needed by an elevated administrator.
    # ICACLS /setowner can fail with access denied despite an elevated token.
    subprocess.run(["takeown.exe", "/F", str(target), "/A", "/R"],
                   check=True, capture_output=True, stdin=subprocess.DEVNULL,
                   creationflags=subprocess.CREATE_NO_WINDOW)
    # Administrators and SYSTEM own every input consumed by this elevated task.
    subprocess.run(["icacls.exe", str(target), "/reset", "/Q"],
                   check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    subprocess.run([
        "icacls.exe", str(target), "/inheritance:r", "/grant:r",
        "*S-1-5-18:(OI)(CI)F", "*S-1-5-32-544:(OI)(CI)F", "*S-1-5-32-545:(OI)(CI)RX",
        "/Q",
    ], check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    # Recursive inheritance removal leaves regular files with an empty ACL:
    # (OI)/(CI) grants apply to directories. Reset children only after the root
    # has its final ACL, preserving both normal launch and protected updates.
    for child in target.iterdir():
        _inherit_installation_permissions(child)
    action = subprocess.list2cmdline([
        "powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
        "-WindowStyle", "Hidden", "-File", str(script),
    ])
    subprocess.run([
        "schtasks.exe", "/Create", "/TN", UPDATE_TASK_NAME, "/TR", action,
        "/SC", "HOURLY", "/MO", "1", "/RU", "SYSTEM", "/RL", "HIGHEST", "/F",
    ], check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    # Users may request execution, but cannot change the elevated action.
    permission_script = (
        "$scheduler=New-Object -ComObject Schedule.Service;$scheduler.Connect();"
        f"$task=$scheduler.GetFolder('\\').GetTask('{UPDATE_TASK_NAME}');"
        "$sddl=$task.GetSecurityDescriptor(4);"
        "$task.SetSecurityDescriptor($sddl+'(A;;GRGX;;;BU)',0)"
    )
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
                    "-Command", permission_script],
                   check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    return True


def is_protected_installation(target: Path) -> bool:
    """Accept Program Files locations without junctions or symbolic links."""
    resolved = target.absolute()
    roots = [Path(os.environ[key]).resolve() for key in ("ProgramFiles", "ProgramFiles(x86)") if os.environ.get(key)]
    if not any(resolved.is_relative_to(root) and resolved != root for root in roots):
        return False
    return not any(path.is_symlink() or path.is_junction() for path in (resolved, *resolved.parents))
