"""Shared temporary storage policy, disk reserve, and abandoned-run cleanup."""

from contextlib import contextmanager
import json
import logging
import os
from pathlib import Path
import shutil
import tempfile
from threading import RLock
from time import time

from services.app_data_paths import app_data_file
from services.result import Result
from services.texture.process_status import is_process_running

WORK_DIRECTORY_ENV = "GITTERBURG_WORK_DIR"
SETTINGS_FILE = "work_directory_settings.json"
SETTINGS_KEY = "temporary_work_folder"
DISK_RESERVE_BYTES = 2 * 1024**3
ORPHAN_MAX_AGE_SECONDS = 24 * 60 * 60
OWNER_FILE = ".gitterburg-owner.json"
_write_lock = RLock()
logger = logging.getLogger(__name__)


def saved_work_directory() -> str:
    """Read the user preference without applying the environment override."""
    try:
        document = json.loads(app_data_file(SETTINGS_FILE).read_text(encoding="utf-8"))
        value = document.get(SETTINGS_KEY, "")
        return value if isinstance(value, str) else ""
    except (OSError, ValueError, AttributeError):
        return ""


def save_work_directory(value: str) -> Result[None]:
    """Persist the selected folder using the application's per-user JSON store."""
    try:
        path = app_data_file(SETTINGS_FILE)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({SETTINGS_KEY: value.strip()}), encoding="utf-8")
        return Result.ok(None)
    except OSError as error:
        return Result.fail(str(error))


def work_directory() -> Path:
    """Resolve env, preference, then system temp; verify that writes work."""
    selected = os.environ.get(WORK_DIRECTORY_ENV, "").strip() or saved_work_directory()
    fallback = Path(tempfile.gettempdir()).resolve()
    if not selected:
        return fallback
    path = Path(os.path.expandvars(selected)).expanduser()
    try:
        path.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=path) as probe:
            probe.write(b"1")
            probe.flush()
        return path.resolve()
    except (OSError, ValueError) as error:
        logger.warning("Temporary work folder %s is unusable; using %s: %s", path, fallback, error)
        return fallback


def temporary_work_directory(prefix: str = "gitterburg-work-"):
    """Create a managed temporary run directory and identify its live owner."""
    directory = tempfile.TemporaryDirectory(prefix=prefix, dir=work_directory())
    try:
        (Path(directory.name) / OWNER_FILE).write_text(json.dumps({"process_id": os.getpid()}), encoding="ascii")
    except OSError:
        directory.cleanup()
        raise
    return directory


def publish_work_file(source: Path, destination: Path) -> None:
    """Publish across volumes atomically using a guarded destination-side copy."""
    try:
        source.replace(destination)
        return
    except OSError as error:
        # Windows ERROR_NOT_SAME_DEVICE / POSIX EXDEV only.
        if getattr(error, "winerror", None) != 17 and error.errno != 18:
            raise
    with disk_write_guard(destination.parent, source.stat().st_size):
        descriptor, name = tempfile.mkstemp(prefix="gitterburg-publish-", dir=destination.parent)
        os.close(descriptor)
        staged = Path(name)
        try:
            shutil.copyfile(source, staged)
            staged.replace(destination)
            source.unlink()
        finally:
            staged.unlink(missing_ok=True)


def installation_transaction_directory(target_parent: Path) -> Path:
    """Keep installer rollback renames on the installation volume."""
    root = work_directory()
    if root.stat().st_dev != target_parent.stat().st_dev:
        # An installer transaction must preserve same-volume atomic renames;
        # its last good backup must also survive rollback failure.
        root = target_parent
    directory = Path(tempfile.mkdtemp(prefix="gitterburg-install-", dir=root))
    (directory / OWNER_FILE).write_text(json.dumps({"process_id": os.getpid()}), encoding="ascii")
    return directory


def disk_space_error(folder: Path) -> str:
    """Return the actionable generation error shared by all large writers."""
    return (f"Not enough disk space in {folder}; free space or choose another "
            "temporary work folder in Settings")


@contextmanager
def disk_write_guard(folder: Path, byte_count: int):
    """Serialize local writes and retain a 2 GiB free-space reserve."""
    with _write_lock:
        if shutil.disk_usage(folder).free - max(0, byte_count) < DISK_RESERVE_BYTES:
            raise OSError(disk_space_error(folder))
        yield


def cleanup_orphaned_work_directories() -> None:
    """Remove only old, unowned gitterburg-* children of the selected folder."""
    root = work_directory()
    try:
        candidates = list(root.glob("gitterburg-*"))
    except OSError:
        logger.warning("Could not inspect temporary work folder %s", root, exc_info=True)
        return
    for path in candidates:
        try:
            if path.is_symlink() or path.is_junction() or not path.is_dir():
                continue
            if path.resolve().parent != root or time() - path.stat().st_mtime <= ORPHAN_MAX_AGE_SECONDS:
                continue
            owners = [path / OWNER_FILE, path / "owner.json", *path.glob("*/owner.json")]
            if any(_has_live_owner(owner) for owner in owners):
                continue
            backup = path / "backup"
            if backup.is_dir() and any(backup.iterdir()):
                continue  # Retain the last good installer backup after failed rollback.
            shutil.rmtree(path)
        except OSError:
            logger.warning("Could not remove abandoned work directory %s", path, exc_info=True)


def _has_live_owner(path: Path) -> bool:
    try:
        owner = json.loads(path.read_text(encoding="ascii"))
        return is_process_running(int(owner["process_id"]))
    except (OSError, ValueError, KeyError, TypeError):
        return False
