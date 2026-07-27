# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

from constants import RUST_ACCELERATION_MODULE_NAME
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules
from PyInstaller.utils.hooks import get_package_paths

block_cipher = None

datas = []
binaries = []
hiddenimports = []

for package in ["vedo", "pyvista", "vtkmodules", "scipy", "tetgen"]:
    pkg_datas, pkg_bins, pkg_hidden = collect_all(package)
    datas += pkg_datas
    binaries += pkg_bins
    hiddenimports += pkg_hidden

datas += collect_data_files("pyvista")
hiddenimports += collect_submodules("vtkmodules")
hiddenimports += [
    RUST_ACCELERATION_MODULE_NAME,
    "services.region_project_interphase_worker",
    "services.region_project_worker",
]
_, ocp_dir = get_package_paths("OCP")
binaries += [(str(path), "OCP") for path in Path(ocp_dir).glob("OCP*.pyd")]
ocp_libs_dir = Path(ocp_dir).parent / "cadquery_ocp.libs"
binaries += [(str(path), "cadquery_ocp.libs") for path in ocp_libs_dir.glob("*.dll")]
for asset in Path("assets").rglob("*"):
    if asset.is_file():
        datas.append((str(asset), str(asset.parent)))
datas.append(("LICENSE.md", "."))

a = Analysis(
    ["application_entry.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Gitterburg",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon="installer_assets\\gitterburg_icon.ico",
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="Gitterburg",
)
