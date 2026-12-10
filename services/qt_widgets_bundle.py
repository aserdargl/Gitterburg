"""Prepare and collect the optional C++ Qt Widgets library for PyInstaller."""

import os
from pathlib import Path
import shutil
import subprocess
import sys


QT_SDK_ENV = "GITTERBURG_QT_SDK"
_STAGED_DLL_ENV = "GITTERBURG_STAGED_QT_WIDGETS"
_ROOT = Path(__file__).resolve().parents[1]


def qt_widgets_binaries() -> list[tuple[str, str]]:
    if sys.platform != "win32":
        return []

    from ui_components.native_workbench import load_native_workbench, native_workbench_library_path

    staged = os.environ.get(_STAGED_DLL_ENV)
    path = Path(staged) if staged else native_workbench_library_path()
    if load_native_workbench(path) is None:
        if staged:
            raise RuntimeError(f"The staged Qt Widgets DLL does not match the PySide runtime: {path}")
        return []
    return [(str(path), ".")]


def qt_widgets_build_environment(workspace: Path) -> dict[str, str]:
    """Stage a fresh DLL when a Qt SDK is configured and pass it to PyInstaller."""
    environment = os.environ.copy()
    sdk = environment.get(QT_SDK_ENV)
    if sys.platform != "win32" or not sdk:
        return environment

    from ui_components.native_workbench import native_workbench_library_path

    build = workspace / "qt_widgets_x"
    install = build / "install_x"
    cmake = _cmake_command()
    subprocess.run(
        [cmake, "-S", str(_ROOT / "cpp" / "qt_widgets"), "-B", str(build), "-A", "x64",
         f"-DCMAKE_PREFIX_PATH={Path(sdk).resolve()}"],
        check=True,
    )
    subprocess.run([cmake, "--build", str(build), "--config", "Release"], check=True)
    subprocess.run([cmake, "--install", str(build), "--config", "Release", "--prefix", str(install)], check=True)
    environment[_STAGED_DLL_ENV] = str(install / native_workbench_library_path().name)
    return environment


def _cmake_command() -> str:
    cmake = shutil.which("cmake")
    if cmake:
        return cmake

    program_files = os.environ.get("ProgramFiles(x86)")
    if program_files:
        locator = Path(program_files) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
        if locator.is_file():
            completed = subprocess.run(
                [str(locator), "-latest", "-products", "*", "-find",
                 r"Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe"],
                check=True, capture_output=True, text=True,
            )
            for path in completed.stdout.splitlines():
                if Path(path).is_file():
                    return path
    raise RuntimeError(f"CMake is required when {QT_SDK_ENV} is configured.")


if __name__ == "__main__":
    environment = qt_widgets_build_environment(Path(sys.argv[1]))
    raise SystemExit(subprocess.call([sys.executable, "-m", "PyInstaller", *sys.argv[2:]], env=environment))
