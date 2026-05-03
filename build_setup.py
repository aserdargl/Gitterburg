from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent

GENERATED_DIRS = (
    "build_release",
    "dist_release",
)

PY_CACHE_NAMES = {
    "__pycache__",
    ".pytest_cache",
}

SKIP_CLEAN_DIRS = {
    ".git",
    ".idea",
    ".venv",
    ".claude",
    "vendor",
    "dist_installer",
}

REQUIRED_ASSETS = (
    "ALD.spec",
    "main_ui.py",
    "version.txt",
    "ALD.png",
    "ALD_icon.png",
    "Background1.jpg",
    "installer_assets/ALDSetup.iss",
    "installer_assets/ALD_icon.ico",
    "installer_assets/wizard_image.bmp",
    "installer_assets/wizard_small.bmp",
)


def remove_tree(path: Path, *, required: bool = True) -> None:
    if not path.exists():
        return
    for child in path.rglob("*"):
        try:
            child.chmod(0o700)
        except OSError:
            pass
    try:
        shutil.rmtree(path, ignore_errors=False)
    except OSError as exc:
        if required:
            raise
        print(f"[clean] warning: could not remove {path}: {exc}")


def clean_generated_files() -> None:
    for name in GENERATED_DIRS:
        path = ROOT / name
        if path.exists():
            print(f"[clean] removing {path}")
            remove_tree(path)

    for path in ROOT.rglob("*"):
        if any(part in SKIP_CLEAN_DIRS for part in path.relative_to(ROOT).parts):
            continue
        if path.name in PY_CACHE_NAMES and path.is_dir():
            print(f"[clean] removing {path}")
            remove_tree(path, required=False)


def validate_assets() -> None:
    missing = [item for item in REQUIRED_ASSETS if not (ROOT / item).exists()]
    if missing:
        joined = "\n  - ".join(missing)
        raise SystemExit(f"Missing required setup assets:\n  - {joined}")
    print("[check] setup assets OK")


def run_installer_build() -> None:
    script = ROOT / "build_installer.ps1"
    if not script.exists():
        raise SystemExit(f"Missing build script: {script}")

    command = [
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script),
    ]
    print("[build] running build_installer.ps1")
    completed = subprocess.run(command, cwd=ROOT)
    if completed.returncode != 0:
        raise SystemExit(completed.returncode)


def newest_installer() -> Path | None:
    output_dir = ROOT / "dist_installer"
    if not output_dir.exists():
        return None
    installers = sorted(output_dir.glob("LatticeDesigner Setup *.exe"), key=lambda item: item.stat().st_mtime, reverse=True)
    return installers[0] if installers else None


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Clean generated files, validate assets, and build the LatticeDesigner setup installer.",
    )
    parser.add_argument(
        "--no-clean",
        action="store_true",
        help="Skip cleanup of generated build folders and Python cache folders.",
    )
    args = parser.parse_args()

    if not args.no_clean:
        clean_generated_files()
    validate_assets()
    run_installer_build()

    installer = newest_installer()
    if installer is None:
        print("[done] PyInstaller build finished, but no setup exe was found. Check Inno Setup installation.")
        return 0

    size_mb = installer.stat().st_size / (1024 * 1024)
    print(f"[done] installer: {installer}")
    print(f"[done] size: {size_mb:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
