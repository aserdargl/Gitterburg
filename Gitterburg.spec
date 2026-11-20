# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

from constants import RUST_ACCELERATION_MODULE_NAME
from PyInstaller.utils.hooks import collect_all, collect_data_files
from PyInstaller.utils.hooks import get_package_paths
from services.mesh_native_bundle import mesh_bundle
from services.texture.public_api_constants import TEXTURE_PUBLIC_EXPORTS
from ui_components.public_api_constants import UI_COMPONENT_PUBLIC_EXPORTS

block_cipher = None

datas = []
binaries = []
hiddenimports = []
mesh_datas, mesh_binaries, mesh_hiddenimports = mesh_bundle()
datas += mesh_datas
binaries += mesh_binaries
hiddenimports += mesh_hiddenimports


def runtime_submodule(module_name):
    """Return whether a package submodule belongs in the production runtime."""
    parts = set(module_name.lower().split("."))
    return not parts.intersection({"test", "tests", "examples"})


for package in ["vedo", "pyvista", "vtkmodules", "scipy", "tetgen"]:
    pkg_datas, pkg_bins, pkg_hidden = collect_all(
        package,
        filter_submodules=runtime_submodule,
        exclude_datas=["**/tests/**", "**/examples/**"],
    )
    datas += pkg_datas
    binaries += pkg_bins
    hiddenimports += pkg_hidden

datas += collect_data_files("pyvista")
hiddenimports += [
    RUST_ACCELERATION_MODULE_NAME,
    "manifold3d",
    "services.region_project_interphase_worker",
    "services.region_project_worker",
]
hiddenimports += [
    f"services.texture{module_name}"
    for module_name, _attribute_name in TEXTURE_PUBLIC_EXPORTS.values()
]
hiddenimports += [
    f"ui_components{module_name}"
    for module_name, _attribute_name in UI_COMPONENT_PUBLIC_EXPORTS.values()
]
_, ocp_dir = get_package_paths("OCP")
binaries += [(str(path), "OCP") for path in Path(ocp_dir).glob("OCP*.pyd")]
ocp_libs_dir = Path(ocp_dir).parent / "cadquery_ocp.libs"
binaries += [(str(path), "cadquery_ocp.libs") for path in ocp_libs_dir.glob("*.dll")]
for asset in Path("assets").rglob("*"):
    if asset.is_file():
        datas.append((str(asset), str(asset.parent)))
datas.append(("LICENSE.md", "."))
datas.append(("version.txt", "."))

a = Analysis(
    ["launch_gitterburg.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "IPython",
        "_pytest",
        "pytest",
        "tkinter",
        "vtkmodules.test",
        "vtkmodules.web",
        "vtkmodules.wx",
    ],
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
