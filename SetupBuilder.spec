# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
from services.qt_widgets_bundle import qt_widgets_binaries


a = Analysis(
    ["setup_builder_ui.py"],
    pathex=[],
    binaries=qt_widgets_binaries(),
    datas=[
        ("assets/images/spin-up-blue.svg", "assets/images"),
        ("assets/images/spin-down-blue.svg", "assets/images"),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
# Qt on Windows uses system ICU. PATH may contain incompatible third-party ICU
# builds (for example Poppler); bundling those breaks QtCore on startup.
a.binaries = [entry for entry in a.binaries
              if not (Path(entry[0]).name.lower().startswith("icu")
                      and entry[0].lower().endswith(".dll"))]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Gitterburg Setup Builder",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="installer_assets\\gitterburg_icon.ico",
)
