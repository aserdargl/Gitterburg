"""Stage the verified OrcaSlicer runtime in the Windows installer payload."""

import hashlib
import os
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile
from urllib.request import urlopen
from zipfile import ZipFile


ORCA_RELEASE = "v2.5.3"
ORCA_ARCHIVE = "OrcaSlicer_Windows_V2.5.3_x64_portable.zip"
ORCA_SHA256 = "b584b648c650e317fa506490317a57f38d1cf9b71d94656c717ce8ed395ea5e2"
ORCA_REPOSITORY = "https://github.com/OrcaSlicer/OrcaSlicer"


def _verified(path: Path, sha256: str) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == sha256


def cache_orca_runtime() -> Path:
    """Use the pinned archive offline when cached or supplied on the build host."""
    url = f"{ORCA_REPOSITORY}/releases/download/{ORCA_RELEASE}/{ORCA_ARCHIVE}"
    return cache_verified_file(ORCA_ARCHIVE, url, ORCA_SHA256, override="GITTERBURG_ORCA_ARCHIVE")


def cache_verified_file(filename, url, sha256, *, override=None) -> Path:
    supplied = os.environ.get(override) if override else None
    if supplied:
        archive = Path(supplied).expanduser().resolve()
        if not _verified(archive, sha256):
            raise ValueError(f"File does not match {filename}: {archive}")
        return archive

    folder = Path(os.environ["LOCALAPPDATA"]) / "Gitterburg" / "build-cache"
    folder.mkdir(parents=True, exist_ok=True)
    archive = folder / filename
    if _verified(archive, sha256):
        return archive

    with NamedTemporaryFile(dir=folder, suffix=".download", delete=False) as output:
        pending = Path(output.name)
    try:
        with urlopen(url, timeout=60) as response, pending.open("wb") as output:
            shutil.copyfileobj(response, output, length=1024 * 1024)
        if not _verified(pending, sha256):
            raise ValueError(f"Download failed SHA-256 verification: {filename}")
        pending.replace(archive)
    finally:
        pending.unlink(missing_ok=True)
    return archive


def stage_orca_runtime(archive: Path, app_directory: Path) -> Path:
    """Keep Orca's original DLL, resource and license layout beside the app."""
    runtime = app_directory / "OrcaSlicer"
    stage_verified_zip(archive, ORCA_SHA256, runtime, "orca-slicer.exe",
                       ("OrcaSlicer.dll", "LICENSE.txt", "resources/profiles/BBL.opc"))
    (runtime / "CORRESPONDING-SOURCE.txt").write_text(
        f"OrcaSlicer {ORCA_RELEASE}\n"
        f"Upstream release: {ORCA_REPOSITORY}/releases/tag/{ORCA_RELEASE}\n"
        f"Corresponding source: {ORCA_REPOSITORY}/archive/refs/tags/{ORCA_RELEASE}.tar.gz\n"
        "License: see LICENSE.txt in this directory.\n",
        encoding="ascii",
    )
    return runtime


def stage_verified_zip(archive, sha256, runtime, executable_name, required):
    if not _verified(archive, sha256):
        raise ValueError(f"Archive failed SHA-256 verification: {archive}")
    with ZipFile(archive) as package:
        executable, = (item for item in package.namelist()
                       if item.rsplit("/", 1)[-1].casefold() == executable_name.casefold())
        prefix = executable[: -len(executable_name)]
        members = set(package.namelist())
        for name in required:
            if prefix + name not in members:
                raise ValueError(f"Missing {runtime.name} runtime file: {name}")
        runtime.mkdir()
        for entry in package.infolist():
            if entry.is_dir() or not entry.filename.startswith(prefix):
                continue
            target = (runtime / entry.filename.removeprefix(prefix)).resolve()
            if not target.is_relative_to(runtime.resolve()):
                raise ValueError(f"Unexpected {runtime.name} archive path: {entry.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with package.open(entry) as source, target.open("wb") as output:
                shutil.copyfileobj(source, output)
