# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['sweetspot_combined.py'],
    pathex=[],
    binaries=[],
    datas=[('config.json', '.'), ('icon-192.png', '.'), ('icon-512.png', '.'), ('logo.jpg', '.'), ('logo.ico', '.'), ('royal_R_3d_loop.gif', '.')],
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
    name='Bitaxe-Sweetspot-TMP',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
