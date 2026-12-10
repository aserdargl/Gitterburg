# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

from constants import RUST_ACCELERATION_MODULE_NAME
from PyInstaller.utils.hooks import collect_all, get_package_paths
from services.qt_widgets_bundle import qt_widgets_binaries


datas = []
binaries = qt_widgets_binaries()
hiddenimports = ["manifold3d", RUST_ACCELERATION_MODULE_NAME]
excluded_accidental_dlls = {"icudt78.dll", "icuuc.dll"}


def runtime_submodule(module_name):
    """Exclude development-only modules from the CadBurg runtime."""
    parts = set(module_name.lower().split("."))
    return not parts.intersection({"test", "tests", "examples"})


for package in ("vtkmodules",):
    package_datas, package_binaries, package_hidden = collect_all(
        package, filter_submodules=runtime_submodule,
        exclude_datas=["**/tests/**", "**/examples/**"],
    )
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hidden

_, ocp_dir = get_package_paths("OCP")
binaries += [(str(path), "OCP") for path in Path(ocp_dir).glob("OCP*.pyd")]
ocp_libraries = Path(ocp_dir).parent / "cadquery_ocp.libs"
binaries += [(str(path), "cadquery_ocp.libs") for path in ocp_libraries.glob("*.dll")]

a = Analysis(
    ["main2.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["IPython", "pytest", "tkinter", "vtkmodules.test", "vtkmodules.web"],
    noarchive=False,
    optimize=0,
)
a.binaries = type(a.binaries)(
    item for item in a.binaries if Path(item[0]).name.lower() not in excluded_accidental_dlls
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="CadBurg",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon="installer_assets\\gitterburg_icon.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="CadBurg",
)
