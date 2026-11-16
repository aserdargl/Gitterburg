# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['D:\\MySoftware\\Gitterburg\\.build_setup_tmp\\gitterburg_setup_wizard.py'],
    pathex=['D:\\MySoftware\\Gitterburg'],
    binaries=[],
    datas=[('installer_assets\\gitterburg_icon.ico', '.'), ('installer_assets\\setup_media\\kadim_bir_nizam.mp3', '.'), ('installer_assets\\setup_media\\setup_slide_01.bmp', '.'), ('installer_assets\\setup_media\\setup_slide_02.bmp', '.'), ('installer_assets\\setup_media\\setup_slide_03.bmp', '.'), ('installer_assets\\setup_media\\setup_slide_04.bmp', '.'), ('installer_assets\\gitterburg_auto_update.ps1', '.'), ('LICENSE.md', '.'), ('D:\\MySoftware\\Gitterburg\\.build_setup_tmp\\Gitterburg_Setup.zip', '.')],
    hiddenimports=[],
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
    a.binaries,
    a.datas,
    [],
    name='1.0 Paderborn Gitterburg',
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
    uac_admin=True,
    icon=['installer_assets\\gitterburg_icon.ico'],
)
