from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from build_setup import ensure_build_dependencies


ROOT = Path(__file__).resolve().parent
DIST_DIRECTORY = ROOT / "dist_branded"
BUILD_DIRECTORY = ROOT / "build_branded"
BRAND_SPECS = ("Gitterburg.spec", "Kafes.spec")


def build_brand(spec_filename: str) -> None:
    """Build one branded executable from the shared source tree."""
    command = _pyinstaller_command(spec_filename)
    subprocess.run(command, cwd=ROOT, check=True)


def _pyinstaller_command(spec_filename: str) -> list[str]:
    return [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--distpath",
        str(DIST_DIRECTORY),
        "--workpath",
        str(BUILD_DIRECTORY),
        spec_filename,
    ]


def main() -> None:
    """Build Gitterburg and Kafes executables from the same source."""
    ensure_build_dependencies()
    for spec_filename in BRAND_SPECS:
        build_brand(spec_filename)


if __name__ == "__main__":
    main()

