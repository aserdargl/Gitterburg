"""Stage pinned PrusaSlicer and UVtools distributions beside Gitterburg."""

from pathlib import Path
import shutil

from setup_orca_runtime import cache_verified_file, stage_verified_zip


PRUSA_REPO = "https://github.com/prusa3d/PrusaSlicer"
PRUSA_TAG = "version_2.9.4"
PRUSA_ZIP = "PrusaSlicer-2.9.4.zip"
PRUSA_SHA256 = "1eee41ed81134797936cc69ba9f8caa179ae066f5c00fe405a199291b5af860a"
PRUSA_LICENSE_SHA256 = "282751b8c98ee9e445346eb57a992c9ecbe25ed8dd554df046777313e19b10f9"
UVTOOLS_REPO = "https://github.com/sn4k3/UVtools"
UVTOOLS_TAG = "v7.2.0"
UVTOOLS_ZIP = "UVtools_win-x64_v7.2.0.zip"
UVTOOLS_SHA256 = "a706a0bc3e56f47f55b2b5b9ae246f36960a86fe43b715ccb22bb03dafccb64e"


def cache_sla_runtimes() -> tuple[Path, Path, Path]:
    prusa = cache_verified_file(PRUSA_ZIP, f"{PRUSA_REPO}/releases/download/{PRUSA_TAG}/{PRUSA_ZIP}",
                                PRUSA_SHA256, override="GITTERBURG_PRUSA_ARCHIVE")
    uvtools = cache_verified_file(UVTOOLS_ZIP, f"{UVTOOLS_REPO}/releases/download/{UVTOOLS_TAG}/{UVTOOLS_ZIP}",
                                  UVTOOLS_SHA256, override="GITTERBURG_UVTOOLS_ARCHIVE")
    license_file = cache_verified_file(
        "PrusaSlicer-2.9.4-LICENSE", f"https://raw.githubusercontent.com/prusa3d/PrusaSlicer/{PRUSA_TAG}/LICENSE",
        PRUSA_LICENSE_SHA256, override="GITTERBURG_PRUSA_LICENSE",
    )
    return prusa, uvtools, license_file


def stage_sla_runtimes(archives: tuple[Path, Path, Path], app_directory: Path) -> None:
    prusa, uvtools, license_file = archives
    prusa_dir, uvtools_dir = app_directory / "PrusaSlicer", app_directory / "UVtools"
    stage_verified_zip(prusa, PRUSA_SHA256, prusa_dir, "prusa-slicer-console.exe",
                       ("PrusaSlicer.dll", "resources/profiles/PrusaResearchSLA.ini"))
    stage_verified_zip(uvtools, UVTOOLS_SHA256, uvtools_dir, "UVtoolsCmd.exe",
                       ("UVtoolsCmd.dll", "LICENSE"))
    shutil.copyfile(license_file, prusa_dir / "LICENSE")
    for directory, repo, tag in ((prusa_dir, PRUSA_REPO, PRUSA_TAG), (uvtools_dir, UVTOOLS_REPO, UVTOOLS_TAG)):
        (directory / "CORRESPONDING-SOURCE.txt").write_text(
            f"{directory.name} {tag}\n"
            f"Upstream release: {repo}/releases/tag/{tag}\n"
            f"Corresponding source: {repo}/archive/refs/tags/{tag}.tar.gz\n"
            "License: see LICENSE in this directory.\n",
            encoding="ascii",
        )
